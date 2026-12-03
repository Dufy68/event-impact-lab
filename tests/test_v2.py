import json,tempfile,unittest,sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from evidence import financial_checks,normalized,brief_checks
from sources import sec_candidates,acquire,document,ticker
from lab import Harness,load

class FinancialTests(unittest.TestCase):
 def test_product_ids_and_contextual_years_are_not_money(self):
  errors,_=financial_checks({'text':'In 2025 H20 requires licenses; the charge is $5.5 billion.'},'Expected charge: approximately $5.5 billion.')
  self.assertEqual(errors,[])
 def test_equivalent_units(self):
  self.assertFalse(financial_checks({'text':'USD 5,500 million charge.'},'Expected charge: $5.5 billion.')[0])
 def test_wrong_currency_and_amount(self):
  for text in ['HKD 5.5 billion charge.','$6.5 billion charge.']:
   self.assertTrue(financial_checks({'text':text},'Expected charge: $5.5 billion.')[0])
 def test_percentage_and_per_share_units(self):
  claim={'text':'Margin was 60.5%; EPS was $0.76.','financial_facts':[{'measure':'margin','value':'60.5','currency':'N/A','unit':'percent','period':'Q1','basis':'actual'},{'measure':'EPS','value':'0.76','currency':'USD','unit':'per share','period':'Q1','basis':'actual'}]}
  self.assertFalse(financial_checks(claim,'Margin was 60.5% and diluted EPS was $0.76.')[0])
  claim['financial_facts'][0]['value']='61.5'
  self.assertTrue(financial_checks(claim,'Margin was 60.5% and diluted EPS was $0.76.')[0])
 def test_expected_not_actual(self):
  claim={'text':'Charge of $5.5 billion.','financial_facts':[{'measure':'charge','value':'5.5','currency':'USD','unit':'billion','period':'FY2026Q1','basis':'actual'}]}
  self.assertTrue(financial_checks(claim,'Results are expected to include up to $5.5 billion of charges.')[0])
 def test_sales_not_charge(self):
  c={'text':'$400 million.','financial_facts':[{'measure':'charge','value':'400','currency':'USD','unit':'million','period':'Q3','basis':'potential'}]}
  self.assertTrue(financial_checks(c,'Approximately $400 million in potential sales to China.')[0])
 def test_typographic_normalization(self):
  self.assertEqual(normalized('Company’s  expected\ncharge'),normalized("Company's expected charge"))
 def test_multi_passage_claim(self):
  docs=[{'id':'a','ticker':'X','published_date':'2025-01-01','url':'https://example.org/a','kind':'test','text':'Expected charge: $5.5 billion.'},{'id':'b','ticker':'X','published_date':'2025-02-01','url':'https://example.org/b','kind':'test','text':'An actual charge of $4.5 billion was incurred.'}]
  with tempfile.TemporaryDirectory() as tmp:
   h=Harness({'ticker':'X','event':'test','assessment_time':'2025-03-01T00:00:00Z'},documents=docs,out_dir=tmp)
   for d in docs:h.tool('test',{'action':'read','id':d['id']})
   claim={'text':'The $5.5 billion estimate differs from the $4.5 billion actual charge.','evidence_refs':[{'evidence_id':d['id'],'quote':d['text']} for d in docs]}
   ok,bad=h.validate({'claims':[claim]});self.assertEqual(len(ok),1);self.assertEqual(bad,[])
 def test_missing_brief_fields_flagged(self):
  self.assertTrue(brief_checks({'claims':[{'text':'fact'}]},set()))
 def test_structured_brief_passes_shape_checks(self):
  scenario={'kind':'conditional','label':'conditional','assumptions':['restriction persists'],'direction':'cost pressure','magnitude':'not estimable','horizon':'next reporting period','confidence':{'level':'low','rationale':'one source'},'falsification_conditions':['policy changes'],'evidence_ids':['a']}
  b={'claims':[{'text':'A license is required.'}],'event_summary':'fact','company_exposure':'affected product','transmission_channels':['restriction limits shipments'],'confidence':{'level':'low','rationale':'one source'},'falsification_conditions':['policy changes'],'scenarios':[scenario,dict(scenario,label='alternative')]}
  self.assertEqual(brief_checks(b,{'a'}),[])

class SourceTests(unittest.TestCase):
 def test_ticker_validation(self):
  self.assertEqual(ticker(' nvda '),'NVDA')
  with self.assertRaises(ValueError):ticker('../../etc/passwd')
 def test_sec_cutoff_and_columns(self):
  recent={'form':['8-K','8-K'],'filingDate':['2025-04-15','2025-04-18'],'accessionNumber':['0001-25-001','0001-25-002'],'primaryDocument':['a.htm','b.htm']}
  payload={'filings':{'recent':recent}}
  self.assertEqual(len(sec_candidates(payload,1,'2025-04-17T00:00:00Z')),1)
  recent['form'].append('8-K')
  with self.assertRaises(ValueError):sec_candidates(payload,1,'2025-04-17T00:00:00Z')
 def test_source_failure_is_not_no_evidence(self):
  def fail(url):raise OSError('network unavailable')
  r=acquire('NVDA','2025-04-17T00:00:00Z',download=fail)
  self.assertEqual(r['status'],'unavailable');self.assertFalse(r['documents'])
 def test_sec_company_identity_checked(self):
  with self.assertRaises(ValueError):sec_candidates({'cik':2488},1045810,'2025-04-17T00:00:00Z')
 def test_news_only_does_not_fetch_issuer_financials(self):
  calls=[]
  def download(url):
   calls.append(url)
   return json.dumps({'cik':1045810,'filings':{'recent':{'form':[],'filingDate':[],'accessionNumber':[],'primaryDocument':[]}}}).encode()
  result=acquire('NVDA','2025-06-01T00:00:00Z',categories=['news'],download=download)
  self.assertEqual(len(calls),1)
  self.assertEqual(result['documents'],[])
  self.assertTrue(any(p['status']=='unsupported' for p in result['providers']))
 def test_unregistered_market_is_explicit(self):
  r=acquire('0700.HK','2025-04-17T00:00:00Z')
  self.assertEqual(r['status'],'unsupported')
 def test_source_coverage_tool(self):
  h=Harness(load('cases.json')[0]);self.assertEqual(h.tool('test',{'action':'coverage'})['status'],'local_only')
 def test_api_failure_no_claims_is_not_insufficient(self):
  with tempfile.TemporaryDirectory() as tmp:
   h=Harness(load('cases.json')[-1],out_dir=tmp,max_calls=0,transport=lambda *args:({},{}))
   self.assertEqual(h.run('single')['status'],'run_failed')
if __name__=='__main__':unittest.main()
