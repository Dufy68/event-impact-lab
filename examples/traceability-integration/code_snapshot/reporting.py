"""Build and save the public report after factual and narrative-link checks."""
import hashlib
import json
import os
import time

from evidence import brief_checks
from validation import link_assessment


def build_report(harness, brief, mode, verifier, error, producer):
    accepted, rejected = harness.validate(brief, role=producer)
    if mode == 'preview':
        display = dict(event_summary=None, company_exposure=None, transmission_channels=[],
                       confidence=None, falsification_conditions=[], scenarios=[], observed_outcomes=[],
                       uncertainties=['Offline source extraction only; no AI analysis or verification has run.'])
        links, withheld, warnings = {}, [], []
    else:
        display, links, withheld = link_assessment(brief, accepted)
        warnings = brief_checks(dict(display, claims=accepted), harness.seen)
        warnings += [item['section'] + ' withheld: ' + item['reason'] for item in withheld]
        if any(claim['claim_id_origin'] != 'model' for claim in accepted):
            warnings.append('Some claim IDs were assigned for an older output format; review its traceability.')
    if harness.live_sources and harness.source_status['status'] != 'complete':
        warnings.append('External source coverage is ' + harness.source_status['status'] +
                        '; missing results do not establish absence of disclosures.')
    issues = verifier.get('blocking_issues', []) if isinstance(verifier, dict) else []
    if not isinstance(issues, list):
        issues = ['Malformed verifier result']
    if mode == 'multi' and verifier is None:
        issues = ['Verification did not complete']
    if error and not accepted:
        status = 'run_failed'
    elif not accepted and harness.live_sources and harness.source_status['status'] in ('unavailable', 'unsupported'):
        status = 'retrieval_unavailable'
    elif not accepted:
        status = 'insufficient_evidence'
    elif error or rejected or issues or warnings:
        status = 'partial_needs_review'
    elif mode == 'preview':
        status = 'offline_preview'
    else:
        status = 'draft_needs_human_review'
    return {
        'schema_version': '3.0', 'run_id': harness.id, 'mode': mode, 'status': status,
        'request': harness.request, 'claims': accepted, 'rejected_claims': rejected,
        'impact_assessment': {key: display[key] for key in (
            'event_summary', 'company_exposure', 'transmission_channels', 'confidence', 'falsification_conditions')},
        'scenarios': display['scenarios'], 'observed_outcomes': display['observed_outcomes'],
        'uncertainties': display['uncertainties'], 'narrative_links': links,
        'withheld_statements': withheld, 'brief_warnings': warnings,
        'evidence_access': harness.store.snapshot(), 'source_coverage': harness.source_status,
        'verifier': verifier, 'error': error,
        'metrics': {
            'elapsed_seconds': round(time.monotonic() - harness.started, 3),
            'model_calls': harness.calls, 'usage': harness.usage,
            'eligible_documents': len(harness.allowed), 'accepted_claims': len(accepted),
            'rejected_claims_count': len(rejected), 'withheld_statements_count': len(withheld),
            'accuracy': 'not_measured', 'cost': 'not_priced',
        },
        'model_config': {
            'model': os.environ.get('LLM_MODEL', '') if mode != 'preview' else None,
            'json_mode': os.environ.get('LLM_JSON_MODE') == '1',
            'thinking_mode': os.environ.get('LLM_THINKING_MODE', 'provider_default'),
            'token_field': os.environ.get('LLM_TOKEN_FIELD', 'max_completion_tokens'),
            'max_output_tokens': int(os.environ.get('LLM_MAX_OUTPUT_TOKENS', '1800')),
            'max_calls': harness.max_calls, 'seconds': harness.seconds,
        },
        'source_retrieval_enabled': harness.live_sources,
        'corpus_sha256': hashlib.sha256(json.dumps(harness.docs, sort_keys=True).encode()).hexdigest(),
        'events': harness.events,
    }


def save_report(report, directory):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / (report['run_id'] + '.json')).write_text(json.dumps(report, indent=2))
