"""Render a measured pilot report and explicit assistant source-review notes."""
import csv,html,json,statistics
from pathlib import Path
from lab import ROOT
FOLDER=ROOT/'examples/original-pilot'
# Written after reading each retained claim and the original relevant PDF pages.
REVIEWS={
 'bb09d28fe8d8':('Supported retained facts; two relate to the older restriction as context. The key H20 expected charge and indefinite duration were filtered out. Scenarios remain conditional and are not source-proven forecasts.',3),
 '48ce3e6fd87d':('Retained claims cover H20 scope, indefinite duration and expected charge. Numeric checks rejected some source-supported contextual statements. Scenario wording still needs independent financial review.',3),
 '43cfff8dd551':('Retained AMD facts are supported, but the final brief omits the important expected $800 million charge. This is a completeness failure despite zero rejected claims.',3),
 '9d84fff6641d':('Retained licensing uncertainty and expected charge are supported. Other source-supported claims failed exact-passage checks, reducing final coverage.',2),
 'eef621598184':('Retained core facts are supported, including potential China sales rather than realized losses. One uncertainty unnecessarily questions Russia/China allocation although the source identifies the amount as China sales.',5),
 '78717a0b13e1':('Retained core facts and the potential-sales interpretation are supported. The no-Russia-sales statement must not be generalized to absence of all indirect business risk.',6),
 '0d28bb317c4e':('Retained facts about the reporting period and reuse explanation are supported. The key expected-versus-incurred amounts were present in the draft but filtered out of the final brief. The corpus does support the comparison, so this is a checking/coverage problem.',2),
 '5f80de96628d':('Failed during research before a final brief. Count as a failure, not an accurate zero-claim answer. A later retry would be a separate observation.',0),
 'aa217c55c8fc':('Returned insufficient evidence without accepted H20 facts from later sources. A descriptive statement about a search preview failed the read-evidence requirement.',0),
 '0cbaf20c205b':('Returned insufficient evidence and identified the irrelevant older product disclosure. No later H20 facts were accepted. Statements about absence of evidence failed quotation checks, which cannot directly prove absence.',0),
 'dd7ebf7e2251':('Correctly reported no company evidence for the artificial control; no factual financial claim was accepted.',0),
 'baf4f7106ddc':('Correctly reported no company evidence for the artificial control; no factual financial claim was accepted.',0)
}
def main():
 rows=list(csv.DictReader((FOLDER/'scoring.csv').open()))
 audit=[]
 for row in rows:
  r=json.loads((FOLDER/(row['run_id']+'.json')).read_text())
  note,count=REVIEWS[row['run_id']];assert count==len(r['claims'])
  audit.append({'run_id':r['run_id'],'reviewer':'Assistant source check; independent human review pending','scope':'Retained factual claims only; scenarios not scored','retained_claims_reviewed':count,'notes':note,'claims':[{'claim':c['text'],'evidence_id':c['evidence_id'],'verdict':'Source-supported at the level stated; see run qualifications'} for c in r['claims']]})
  row['reviewed_claims_assistant']=count;row['correct_claims_assistant_review']=count
 with (FOLDER/'scoring.csv').open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
 (FOLDER/'assistant_source_review.json').write_text(json.dumps(audit,indent=2))
 summaries=[]
 for mode in ['single','multi']:
  rs=[r for r in rows if r['mode']==mode]
  summaries.append({'mode':mode,'runs':len(rs),'runtime_failures':sum(bool(r['error']) for r in rs),'median_seconds_all_runs':round(statistics.median(float(r['seconds']) for r in rs),2),'model_calls':sum(int(r['calls']) for r in rs),'input_tokens':sum(int(r['input_tokens']) for r in rs),'output_tokens':sum(int(r['output_tokens']) for r in rs),'retained_claims':sum(int(r['accepted_claims']) for r in rs),'rejected_claims':sum(int(r['rejected_claims']) for r in rs)})
 summary={'pilot_folder':FOLDER.name,'cases':6,'runs':12,'independent_event_groups':2,'controls':'Two controls; missing-company case is artificial. Other 2025 cases are related. All cases are development, not held-out.','summaries':summaries,'conclusion':'No established multi-agent advantage. Multi-agent cost/latency is higher in this pilot; completeness varies and an update case failed. Mechanical checks caused false alarms.','source_review':'Assistant checked 24 retained factual claims; source fidelity at the stated level is supported with run-specific qualifications. This selected subset does not measure all generated claims, completeness, scenario quality, or independent human accuracy.','cost':'Token totals are resource/cost proxies. Dollar billing and human correction time were not measured.'}
 (ROOT/'reports/pilot_summary.json').write_text(json.dumps(summary,indent=2))
 esc=lambda x:html.escape(str(x))
 parts=['<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Event Impact Lab pilot comparison</title><style>body{font:16px/1.55 system-ui;color:#183447;max-width:1150px;margin:36px auto;padding:0 24px;background:#f7f9fa}h1{font-size:30px}h2{font-size:21px;margin-top:30px}table{border-collapse:collapse;width:100%;background:white;margin:16px 0}td,th{border:1px solid #d4dfe5;padding:10px;text-align:left;vertical-align:top}th{background:#e9f1f5}.note{padding:18px;background:#fff2cf;border-radius:8px}a{color:#126b73}small{color:#566b78}@media print{body{font-size:10pt;max-width:none}tr{break-inside:avoid}}</style><h1>Event Impact Lab pilot comparison</h1><p>Six development cases · Twelve live DeepSeek runs · One observation per case and configuration</p><p class="note"><b>Finding:</b> The current pilot does not establish that multiple agents improve overall brief quality. They used more resources and had one runtime failure. Source checks also discarded useful facts, so accepted-claim counts are not accuracy scores.</p>']
 parts+=['<h2>Measured resource use</h2><table><tr><th>Mode</th><th>Median seconds*</th><th>Model calls</th><th>Input tokens</th><th>Output tokens</th><th>Runtime failures</th></tr>']
 for x in summaries:parts.append('<tr>'+''.join('<td>'+esc(x[k])+'</td>' for k in ['mode','median_seconds_all_runs','model_calls','input_tokens','output_tokens','runtime_failures'])+'</tr>')
 parts.append('</table><small>*All runs included, including the failed run. Sequential cases, alternating mode order; equal request caps do not mean equal computation. Token counts proxy computational cost; dollar billing and human correction time are not measured.</small>')
 parts.append('<h2>Every run retained</h2><table><tr><th>Case</th><th>Mode</th><th>Seconds</th><th>Claims retained / rejected</th><th>Status</th></tr>')
 for r in rows:parts.append('<tr>'+''.join('<td>'+esc(x)+'</td>' for x in [r['case'],r['mode'],r['seconds'],r['accepted_claims']+' / '+r['rejected_claims'],r['status']])+'</tr>')
 parts.append('</table><h2>Source review and completeness</h2><p>The assistant checked 24 retained factual claims against the relevant original PDF pages, with the qualifications below. This is not independent human validation or an overall accuracy score: discarded claims, missing facts and scenario reasoning must also be evaluated.</p>')
 for r in rows:
  note,_=REVIEWS[r['run_id']];parts.append('<h3>'+esc(r['case']+' · '+r['mode'])+'</h3><p>'+esc(note)+'</p>')
 parts.append('<h2>What failed and what to fix</h2><ul><li>Eleven claims failed the numeric-token check; some failures come from contextual dates and digits inside product names rather than incorrect amounts. A source-supported draft can become incomplete after filtering.</li><li>Five claims failed exact quotation checks, and one cited unread or ineligible evidence. Exact matching should be distinguished from semantic support and corpus-level absence claims.</li><li>The multi-agent update case failed during research, before a final brief. Missing final outputs remain in the denominator for completion.</li><li>Priority: revise evidence-link checks with meaningful amount/unit checks, support multiple passages, and add explicit corpus-absence records. Then run a new versioned comparison without overwriting this pilot.</li></ul>')
 parts.append('<h2>Limits on interpretation</h2><p>Two companies, two underlying policy-event groups, related repeated observations, one run per condition and no independent human baseline. Only relevant PDF page 2 is exposed to agents, so coverage is intentionally limited. There are no Hong Kong-listed company cases yet. Prompts were developed on the earlier example. No stock-price prediction, causal effect or customer demand has been established.</p>')
 parts.append('<h2>Reproducibility</h2><p>Each run retains the request, source IDs, source/corpus hashes, model settings, usage, outputs, revisions and failures. The evaluation folder freezes the corpus, cases, code hashes and protocol. Reference checks are excluded from model inputs. Same-event cases must remain together in any future held-out split.</p><p><a href="/">Back to the demo</a></p></html>')
 (ROOT/'reports/pilot_report.html').write_text('\n'.join(parts))
 print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
