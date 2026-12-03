"""Regression tests for rejected-fact leakage, role access and checked handoffs."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lab import Harness
from roles import result_errors
from validation import link_assessment

DOC = {'id':'SOURCE', 'title':'Company filing', 'ticker':'X', 'published_date':'2025-01-01',
       'url':'https://example.org/source', 'kind':'test',
       'text':'A license is required for Product X. Expected charges are up to $5.5 billion. Separate actual sales were $2 billion.'}
REQUEST = {'event':'Product X license requirement', 'ticker':'X', 'assessment_time':'2025-02-01T00:00:00Z'}


def claim(identifier='C1', quote='A license is required for Product X.', text=None):
    return {'claim_id':identifier, 'text':text or quote, 'evidence_id':'SOURCE', 'quote':quote, 'financial_facts':[]}


def brief():
    scenario = {'kind':'conditional','label':'Continued restrictions','claim_ids':['C1'],
                'assumptions':['No licenses are granted'], 'direction':'Shipments could be delayed',
                'magnitude':'not estimable', 'horizon':'unknown',
                'confidence':{'level':'low','rationale':'Only a license requirement is disclosed'},
                'falsification_conditions':['Licenses are granted']}
    return {'claims':[claim()], 'event_summary':{'claim_ids':['C1']},
            'company_exposure':{'claim_ids':['C1']},
            'transmission_channels':[{'text':'Without a license, shipments could be delayed.',
                                      'claim_ids':['C1'],'assumptions':['No licenses are granted']}],
            'observed_outcomes':[{'claim_ids':['C1']}],
            'scenarios':[scenario,dict(scenario,label='License granted',assumptions=['A license is granted'])],
            'confidence':{'level':'low','rationale':'One disclosure','claim_ids':['C1']},
            'falsification_conditions':[{'text':'License requirement is lifted','claim_ids':['C1']}],
            'uncertainties':['Approval timing is not established by this evidence.']}


class TraceabilityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def harness(self, **kwargs):
        return Harness(REQUEST, documents=[DOC], out_dir=self.tmp.name, **kwargs)

    def accepted(self, draft):
        h = self.harness()
        h.tool('single_agent', {'action':'read','id':'SOURCE'})
        return h.validate(draft, role='single_agent')[0]

    def run_draft(self, draft):
        def transport(role, messages):
            if len(messages) == 2:
                return {'action':'read','id':'SOURCE'}, {}
            return {'action':'finish','result':draft}, {}
        return self.harness(transport=transport).run('single')

    def test_complete_linked_brief_has_traceable_display(self):
        r = self.run_draft(brief())
        self.assertEqual(r['status'], 'draft_needs_human_review')
        self.assertEqual(r['impact_assessment']['event_summary'], claim()['text'])
        self.assertEqual(r['narrative_links']['event_summary']['claim_ids'], ['C1'])
        self.assertEqual(r['scenarios'][0]['evidence_ids'], ['SOURCE'])
        self.assertEqual(r['evidence_access']['single_agent']['direct_reads'], ['SOURCE'])
        self.assertTrue((Path(self.tmp.name)/(r['run_id']+'.json')).exists())

    def test_rejected_fact_cannot_reappear_in_factual_summary(self):
        draft = brief()
        draft['claims'].append(claim('BAD',text='Actual charges were $99 billion.'))
        draft['event_summary'] = {'claim_ids':['BAD']}
        draft['company_exposure'] = {'claim_ids':['C1','BAD']}
        draft['confidence']['claim_ids'] = ['BAD']
        draft['observed_outcomes'] = [{'claim_ids':['BAD']}]
        draft['scenarios'][0]['claim_ids'] = ['C1','BAD']
        r = self.run_draft(draft)
        self.assertEqual(len(r['claims']), 1)
        self.assertIsNone(r['impact_assessment']['event_summary'])
        self.assertIsNone(r['impact_assessment']['company_exposure'])
        self.assertIsNone(r['impact_assessment']['confidence'])
        self.assertEqual(r['observed_outcomes'], [])
        self.assertEqual(len(r['scenarios']), 1)
        self.assertGreaterEqual(len(r['withheld_statements']), 5)
        self.assertEqual(r['status'], 'partial_needs_review')

    def test_independent_summary_prose_is_not_displayed(self):
        draft = brief()
        draft['event_summary'] = 'The company is bankrupt.'
        draft['company_exposure']['text'] = 'Invented unrelated fact.'
        r = self.run_draft(draft)
        self.assertIsNone(r['impact_assessment']['event_summary'])
        self.assertEqual(r['impact_assessment']['company_exposure'], claim()['text'])

    def test_unlinked_or_new_numeric_interpretation_is_withheld(self):
        draft = brief()
        draft['transmission_channels'][0]['text'] = 'Losses could be $99 billion.'
        draft['falsification_conditions'][0]['claim_ids'] = ['UNKNOWN']
        display, _, withheld = link_assessment(draft, self.accepted(draft))
        self.assertEqual(display['transmission_channels'], [])
        self.assertEqual(display['falsification_conditions'], [])
        self.assertEqual(len(withheld), 2)

    def test_scenario_cannot_supply_an_unrelated_source(self):
        draft = brief()
        draft['scenarios'][0]['evidence_ids'] = ['OTHER']
        display, _, withheld = link_assessment(draft, self.accepted(draft))
        self.assertEqual(len(display['scenarios']), 1)
        self.assertIn('outside', withheld[0]['reason'])

    def test_no_facts_means_no_model_narrative(self):
        draft = brief()
        draft['claims'] = []
        r = self.run_draft(draft)
        self.assertIsNone(r['impact_assessment']['event_summary'])
        self.assertFalse(r['scenarios'])
        self.assertFalse(r['observed_outcomes'])
        self.assertNotIn('Approval timing', str(r['uncertainties']))

    def test_other_roles_reads_do_not_grant_access(self):
        h = self.harness()
        h.tool('event_researcher', {'action':'read','id':'SOURCE'})
        accepted, rejected = h.validate({'claims':[claim()]}, role='company_researcher')
        self.assertFalse(accepted)
        self.assertIn('neither read nor received', rejected[0]['reason'])

    def test_handoff_grants_only_the_received_passage(self):
        h = self.harness()
        h.tool('event_researcher', {'action':'read','id':'SOURCE'})
        h.handoff('event_researcher','impact_analyst', {'claims':[claim()]})
        accepted, _ = h.validate({'claims':[claim()]}, role='impact_analyst')
        self.assertEqual(accepted[0]['evidence_refs'][0]['access_route'], 'handoff_from:event_researcher')
        different = claim(quote='Separate actual sales were $2 billion.')
        self.assertTrue(h.validate({'claims':[different]}, role='impact_analyst')[1])
        h.tool('impact_analyst', {'action':'read','id':'SOURCE'})
        self.assertTrue(h.validate({'claims':[different]}, role='impact_analyst')[0])

    def test_rejected_research_does_not_enter_checked_handoff(self):
        h = self.harness()
        h.tool('event_researcher', {'action':'read','id':'SOURCE'})
        result = h.handoff('event_researcher','impact_analyst', {'claims':[claim(text='Charges were $99 billion.')]})
        self.assertEqual(result['claims'], [])
        self.assertEqual(h.store.snapshot()['impact_analyst']['received_passages'], [])

    def test_duplicate_claim_ids_are_all_rejected(self):
        h = self.harness()
        h.tool('single_agent', {'action':'read','id':'SOURCE'})
        accepted, rejected = h.validate({'claims':[claim(),claim()]}, role='single_agent')
        self.assertEqual(accepted, [])
        self.assertEqual(len(rejected), 2)

    def test_unhashable_references_are_withheld_without_crashing(self):
        draft = brief()
        draft['event_summary']['claim_ids'] = [{}]
        draft['scenarios'][0]['claim_ids'] = [None]
        _, _, withheld = link_assessment(draft, self.accepted(draft))
        self.assertEqual(len(withheld), 2)

    def test_verifier_reads_do_not_expand_analyst_access(self):
        h = self.harness()
        h.tool('event_researcher', {'action':'read','id':'SOURCE'})
        h.handoff('event_researcher','impact_analyst', {'claims':[claim()]})
        context = h.prepare_context('verifier', brief())
        self.assertEqual(len(context['evidence_read_for_review']), 1)
        self.assertTrue(h.validate({'claims':[claim(quote='Separate actual sales were $2 billion.')]}, role='impact_analyst')[1])

    def test_coordinator_tool_access_is_denied(self):
        h = self.harness()
        with self.assertRaises(ValueError): h.tool('coordinator', {'action':'read','id':'SOURCE'})

    def test_malformed_role_outputs_are_rejected(self):
        self.assertTrue(result_errors('verifier', {'blocking_issues':'none','notes':[]}))
        self.assertTrue(result_errors('event_researcher', {'claims':[], 'scenarios':[{}], 'uncertainties':[]}))
        self.assertTrue(result_errors('coordinator', {'event_task':None,'company_task':'company'}))

    def test_full_workflow_passes_checked_evidence_to_analyst(self):
        counts = {}
        def transport(role, messages):
            counts[role] = counts.get(role,0) + 1
            if role == 'coordinator':
                return {'event_task':'event facts','company_task':'exposure facts'}, {}
            if role.endswith('_researcher'):
                if counts[role] == 1: return {'action':'read','id':'SOURCE'}, {}
                return {'claims':[claim()], 'scenarios':[], 'uncertainties':[]}, {}
            if role == 'impact_analyst':
                context = json.loads(messages[1]['content'])['context']
                self.assertEqual(context['event']['claims'][0]['claim_id'], 'C1')
                return brief(), {}
            return {'blocking_issues':[], 'notes':['Scripted semantic check only']}, {}
        r = self.harness(transport=transport).run('multi')
        self.assertEqual(r['status'], 'draft_needs_human_review')
        self.assertEqual(r['claims'][0]['evidence_refs'][0]['access_route'], 'handoff_from:event_researcher')
        self.assertEqual(r['evidence_access']['impact_analyst']['direct_reads'], [])
        self.assertEqual(counts['impact_analyst'], 1)
