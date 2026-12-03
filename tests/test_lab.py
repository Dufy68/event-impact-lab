import json
from pathlib import Path
import tempfile
import unittest
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lab import Harness, eligible, load
CASE=load('cases.json')[0]
DOC=load('documents.json')[0]
class LabTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
 def harness(self, **kw):return Harness(CASE,out_dir=self.tmp.name,**kw)
 def test_source_date_is_publication_not_event(self):
  self.assertFalse(eligible(DOC,'2025-04-10T12:00:00+00:00'))
  self.assertFalse(eligible(DOC,'2025-04-15T23:59:59+00:00'))
  self.assertTrue(eligible(DOC,'2025-04-16T00:00:00+00:00'))
 def test_time_zones_and_undated_sources(self):
  d=dict(DOC,published_at='2025-04-15T17:00:00+00:00')
  self.assertFalse(eligible(d,'2025-04-16T00:59:00+08:00'))
  self.assertTrue(eligible(d,'2025-04-16T01:00:00+08:00'))
  self.assertFalse(eligible({'id':'unknown'},CASE['assessment_time']))
 def test_naive_assessment_rejected(self):
  with self.assertRaises(ValueError):Harness(dict(CASE,assessment_time='2025-04-17'),out_dir=self.tmp.name)
 def test_preview_is_explicit_and_saved(self):
  r=self.harness().run()
  self.assertEqual(r['status'],'offline_preview');self.assertEqual(r['metrics']['model_calls'],0)
  self.assertEqual(r['claims'][0]['source_kind'],'primary_pdf_page')
  self.assertTrue((Path(self.tmp.name)/(r['run_id']+'.json')).exists())
 def test_unknown_ticker_yields_no_claims(self):
  r=Harness(next(c for c in load('cases.json') if c['id']=='missing-exposure'),out_dir=self.tmp.name).run()
  self.assertEqual(r['status'],'insufficient_evidence');self.assertEqual(r['claims'],[])
 def test_unread_fabricated_quote_and_new_number_blocked(self):
  h=self.harness();good={'text':DOC['text'],'evidence_id':DOC['id'],'quote':DOC['text']}
  self.assertTrue(h.validate({'claims':[good]})[1])
  h.tool('test',{'action':'read','id':DOC['id']})
  self.assertEqual(len(h.validate({'claims':[good]})[0]),1)
  for bad in [dict(good,quote='invented quote with no support'),dict(good,text='The charge is 999 billion.'),dict(good,evidence_id='future')]:self.assertTrue(h.validate({'claims':[bad]})[1])
  self.assertTrue(h.validate({'claims':None})[1])
 def test_budget_failure_is_partial_report(self):
  r=self.harness(max_calls=0,transport=lambda *a:({},{})).run('multi')
  self.assertIsNotNone(r['error']);self.assertEqual(r['claims'],[])
  self.assertTrue(any(e['action']=='error' for e in r['events']))
 def test_full_orchestration_with_scripted_transport(self):
  counts={}
  def fake(role,messages):
   counts[role]=counts.get(role,0)+1;n=counts[role]
   if role=='coordinator':return {'action':'finish','result':{'event_task':'Verify H20 event','company_task':'Verify exposure'}},{}
   if role in ('event_researcher','company_researcher','verifier'):
    if n==1:return {'action':'search','query':'H20 NVIDIA'},{}
    if n==2:return {'action':'read','id':DOC['id']},{}
   if role=='verifier':result={'blocking_issues':[],'notes':['Scripted test only']}
   else:result={'claims':[{'text':DOC['text'],'quote':DOC['text'],'evidence_id':DOC['id']}],'scenarios':[],'uncertainties':[]}
   return {'action':'finish','result':result},{'total_tokens':10}
  r=self.harness(transport=fake).run('multi')
  self.assertEqual(r['status'],'partial_needs_review');self.assertIsNone(r['error']);self.assertTrue(r['brief_warnings'])
  self.assertEqual(set(counts),{'coordinator','event_researcher','company_researcher','impact_analyst','verifier'})
  self.assertGreater(r['metrics']['model_calls'],5)
 def test_blocking_verifier_prevents_clean_draft(self):
  def fake(role,messages):
   if role=='coordinator':return {'action':'finish','result':{}},{}
   return {'action':'finish','result':{'claims':[],'blocking_issues':['Missing source']}},{}
  r=self.harness(transport=fake).run('multi');self.assertNotEqual(r['status'],'draft_needs_human_review')
 def test_duplicate_ids_rejected(self):
  with self.assertRaises(ValueError):self.harness(documents=[DOC,DOC])
 def test_tools_cannot_read_future_evidence(self):
  h=Harness(dict(CASE,assessment_time='2025-04-10T00:00:00+00:00'),out_dir=self.tmp.name)
  self.assertIn('error',h.tool('test',{'action':'read','id':DOC['id']}))
  with self.assertRaises(ValueError):h.tool('test',{'action':'execute','code':'anything'})
 def test_wrong_role_result_requests_schema_repair(self):
  count=[0]
  def fake(role,messages):
   count[0]+=1
   result={'blocking_issues':[],'notes':[]} if count[0]==1 else {'claims':[],'scenarios':[],'uncertainties':['No evidence']}
   return {'action':'finish','result':result},{}
  h=self.harness(transport=fake)
  result=h.agent('single_agent','test',steps=2)
  self.assertEqual(count[0],2);self.assertIn('claims',result)
 def test_private_key_loader_and_environment_configuration(self):
  from deepseek import read_key, configure
  from unittest.mock import patch
  keyfile=Path(self.tmp.name)/'credentials'
  keyfile.write_text('export DEEPSEEK_API_KEY="test-only-placeholder"\n')
  self.assertEqual(read_key(keyfile),'test-only-placeholder')
  with patch.dict('os.environ',{},clear=True):
   import os
   configure({'key_file':str(keyfile),'model':'test-model'})
   self.assertEqual(os.environ['LLM_TOKEN_FIELD'],'max_tokens')
   self.assertEqual(os.environ['LLM_THINKING_MODE'],'disabled')
   self.assertEqual(os.environ['LLM_API_KEY'],'test-only-placeholder')
 def test_reference_answer_not_sent_to_agents(self):
  h=self.harness()
  self.assertNotIn('expected',h.request)
 def test_valid_unwrapped_result_is_logged_and_accepted(self):
  def fake(role,messages):return {'claims':[],'scenarios':[],'uncertainties':['No evidence']},{}
  h=self.harness(transport=fake)
  self.assertIn('claims',h.agent('single_agent','test',steps=1))
  self.assertTrue(any(e['action']=='normalized_finish_envelope' for e in h.events))
 def test_malformed_json_recovery_is_bounded(self):
  n=[0]
  def fake(role,messages):
   n[0]+=1
   return ('{' if n[0]==1 else {'action':'finish','result':{'claims':[],'scenarios':[],'uncertainties':['No evidence']}}),{}
  h=self.harness(transport=fake)
  self.assertIn('claims',h.agent('single_agent','test',steps=2));self.assertEqual(h.calls,2)
 def test_original_snapshots_match_hashes(self):
  import hashlib
  root=Path(__file__).resolve().parents[1]
  for doc in load('documents.json'):
   self.assertEqual(doc['kind'],'primary_pdf_page')
   self.assertEqual(hashlib.sha256((root/doc['snapshot']).read_bytes()).hexdigest(),doc['snapshot_sha256'])
 def test_update_source_excluded_from_earlier_case(self):
  h=self.harness()
  self.assertNotIn('NVDA-CFO-20250528',h.allowed)
  case=next(c for c in load('cases.json') if c['id']=='nvda-h20-update')
  h=Harness(case,out_dir=self.tmp.name)
  self.assertIn('NVDA-CFO-20250528',h.allowed)
 def test_all_cases_exclude_reference_fields_from_request(self):
  for case in load('cases.json'):
   h=Harness(case,out_dir=self.tmp.name)
   self.assertEqual(set(h.request),{'event','ticker','assessment_time'})
if __name__=='__main__':unittest.main()
