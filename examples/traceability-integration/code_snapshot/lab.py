"""Research harness: budgets, explicit handoffs and fixed workflow orchestration.

Agent decisions live in agent_runtime.py. Contracts live in roles.py; evidence
access in evidence_store.py; validation and reporting have independent modules.
"""
import argparse
import concurrent.futures
import json
from pathlib import Path
import threading
import time
import uuid

from agent_runtime import run_agent
from evidence_store import EvidenceStore, eligible, load, parse_time
from model_client import complete
from reporting import build_report, save_report
from roles import ROLES
from validation import link_assessment, validate_claims

ROOT = Path(__file__).resolve().parent
RUNTIME_FILES = ('lab.py', 'agent_runtime.py', 'roles.py', 'model_client.py',
                 'evidence_store.py', 'validation.py', 'evidence.py', 'reporting.py',
                 'sources.py', 'deepseek.py')


class Harness:
    def __init__(self, request, documents=None, out_dir=None, max_calls=24, seconds=180,
                 transport=None, progress=None):
        self.progress = progress
        self.stage('sources', 'Checking eligible documents')
        self.request = {key: request[key] for key in ('event', 'ticker', 'assessment_time')}
        self.cutoff = request['assessment_time']
        parse_time(self.cutoff)
        self.docs = load('documents.json') if documents is None else documents
        if len({doc['id'] for doc in self.docs}) != len(self.docs):
            raise ValueError('Document IDs must be unique.')
        self.id = uuid.uuid4().hex[:12]
        self.started = time.monotonic()
        self.max_calls, self.seconds, self.calls = max_calls, seconds, 0
        self.events, self.usage = [], []
        self.lock = threading.Lock()
        self.out_dir = Path(out_dir) if out_dir else ROOT / 'runs'
        self.transport = transport
        self.source_status = {
            'status': 'local_only', 'providers': [],
            'message': 'Only the registered local corpus was searched; external coverage not assessed.',
        }
        self.live_sources = request.get('live_sources', False) is True
        if self.live_sources:
            from sources import acquire
            acquired = acquire(request['ticker'], self.cutoff, categories=['disclosures', 'financials', 'news'])
            self.source_status = {key: value for key, value in acquired.items() if key != 'documents'}
            merged = {doc['id']: doc for doc in self.docs}
            merged.update({doc['id']: doc for doc in acquired['documents']})
            self.docs = list(merged.values())
        self.store = EvidenceStore(self.docs, request['ticker'], self.cutoff)
        self.allowed, self.seen = self.store.allowed, self.store.seen
        self.log('harness', 'source_coverage', self.source_status)
        self.log('harness', 'eligibility', {
            'eligible': list(self.allowed), 'excluded_count': len(self.docs) - len(self.allowed)})

    def stage(self, stage, message):
        if self.progress:
            self.progress({'stage': stage, 'message': message})

    def log(self, role, action, detail):
        with self.lock:
            self.events.append({'elapsed_seconds': round(time.monotonic() - self.started, 3),
                                'role': role, 'action': action, 'detail': detail})

    def budget(self):
        if time.monotonic() - self.started >= self.seconds:
            raise RuntimeError('Run time budget reached.')

    def tool(self, role, action):
        self.budget()
        name = action.get('action')
        if role in ROLES and name not in ROLES[role].tools:
            raise ValueError('Tool is not permitted for this role.')
        if name == 'coverage':
            result = self.source_status
        elif name == 'search':
            result = self.store.search(action.get('query', ''))
        elif name == 'read':
            result = self.store.read(role, action.get('id'))
        else:
            raise ValueError('Only search, read and coverage tools are permitted.')
        self.log(role, name, {'arguments': action, 'result': result})
        return result

    def model(self, role, messages):
        self.budget()
        with self.lock:
            if self.calls >= self.max_calls:
                raise RuntimeError('Model request budget reached.')
            self.calls += 1
        def record_usage(usage):
            with self.lock:
                self.usage.append(usage)
        return complete(role, messages, transport=self.transport,
                        remaining=self.seconds - (time.monotonic() - self.started),
                        log=self.log, record_usage=record_usage)

    def agent(self, role, task, context=None, steps=4):
        return run_agent(self, role, task, context, steps)

    def validate(self, brief, role=None):
        """role=None is a manual compatibility helper; workflows always supply a role."""
        return validate_claims(brief, self.store, role)

    def handoff(self, sender, recipient, research):
        accepted, rejected = self.validate(research, role=sender)
        self.store.receive(recipient, sender, accepted)
        self.log('harness', 'handoff', {
            'from_role': sender, 'to_role': recipient,
            'accepted_claim_ids': [claim['claim_id'] for claim in accepted],
            'rejected_claims': rejected,
        })
        return {'from_role': sender, 'claims': accepted,
                'unverified_evidence_gaps': research.get('uncertainties', []),
                'rejected_claim_count': len(rejected)}

    def prepare_context(self, role, context):
        if role != 'verifier' or not isinstance(context, dict):
            return context
        accepted, rejected = self.validate(context, role='impact_analyst')
        display, links, withheld = link_assessment(context, accepted)
        source_ids = sorted({ref['evidence_id'] for claim in accepted for ref in claim['evidence_refs']})
        evidence = [self.tool(role, {'action': 'read', 'id': doc_id}) for doc_id in source_ids]
        return {'draft': dict(display, claims=accepted, narrative_links=links),
                'evidence_read_for_review': evidence,
                'mechanical_rejections': {'claims': rejected, 'statements': withheld}}

    def multi_workflow(self):
        plan = self.agent('coordinator', 'Plan event research and company exposure research.', steps=2)
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            event = pool.submit(self.agent, 'event_researcher', plan['event_task'], None, 5)
            company = pool.submit(self.agent, 'company_researcher', plan['company_task'], None, 5)
            event_result, company_result = event.result(), company.result()
        context = {
            'event': self.handoff('event_researcher', 'impact_analyst', event_result),
            'company': self.handoff('company_researcher', 'impact_analyst', company_result),
        }
        return self.agent('impact_analyst', 'Produce the cited impact brief. Separate scenarios from facts.', context, 4)

    def run(self, mode='preview'):
        if mode not in ('preview', 'single', 'multi'):
            raise ValueError('Unknown mode')
        error, brief, verifier = None, {}, None
        producer = {'preview': 'preview', 'single': 'single_agent', 'multi': 'impact_analyst'}[mode]
        try:
            if mode == 'preview':
                hits = self.tool('preview', {'action': 'search', 'query': self.request['event']})
                claims = []
                for index, hit in enumerate(hits[:2]):
                    doc = self.tool('preview', {'action': 'read', 'id': hit['id']})
                    claims.append({'claim_id': f'C{index + 1}', 'text': doc['text'],
                                   'quote': doc['text'], 'evidence_id': doc['id']})
                brief = {'claims': claims, 'scenarios': [], 'uncertainties': []}
            elif mode == 'single':
                brief = self.agent('single_agent', 'Research and prepare an evidence-linked impact brief.', steps=self.max_calls)
            else:
                brief = self.multi_workflow()
                verifier = self.agent('verifier', 'Check this draft and return blocking_issues and notes.', brief, 4)
                accepted, rejected = self.validate(brief, role=producer)
                _, _, withheld = link_assessment(brief, accepted)
                if verifier['blocking_issues'] or rejected or withheld:
                    brief = self.agent('impact_analyst', 'Revise once; remove unsupported claims and expose gaps.',
                                       {'draft': brief, 'verifier': verifier,
                                        'checks': rejected, 'withheld_statements': withheld}, 3)
                    verifier = self.agent('verifier', 'Check the revised draft.', brief, 3)
        except Exception as exc:
            error = ('Run incomplete: ' + type(exc).__name__ +
                     '. Check model settings, response schema, tools, or budget.')
            self.log('harness', 'error', {'type': type(exc).__name__})
        self.stage('checks', 'Checking citations and brief completeness')
        report = build_report(self, brief, mode, verifier, error, producer)
        save_report(report, self.out_dir)
        return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--case', default='nvda-h20')
    parser.add_argument('--mode', choices=['preview', 'single', 'multi'], default='preview')
    args = parser.parse_args()
    case = next(case for case in load('cases.json') if case['id'] == args.case)
    print(json.dumps(Harness(case).run(args.mode), indent=2))
