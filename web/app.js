'use strict';
const $ = id => document.getElementById(id);
let cases = [], lastReport, configured = false;
const methodNames = {preview: 'Offline evidence preview', single: 'Single-agent assessment', multi: 'Multi-agent assessment with review'};
const statuses = {
  offline_preview: 'Evidence preview · no AI analysis',
  draft_needs_human_review: 'Draft assessment · review sources',
  partial_needs_review: 'Incomplete assessment · review gaps',
  insufficient_evidence: 'Not enough usable evidence',
  retrieval_unavailable: 'Source retrieval unavailable',
  run_failed: 'Investigation did not complete'
};

function element(tag, text, parent, className) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = String(text);
  if (className) node.className = className;
  if (parent) parent.append(node);
  return node;
}

function text(value) {
  if (value == null) return 'Not provided';
  if (typeof value === 'object') return Array.isArray(value) ? value.map(text).join('; ') : Object.entries(value).map(([k,v]) => `${k.replaceAll('_',' ')}: ${text(v)}`).join('; ');
  return String(value);
}


function evidenceStrength(value) {
  if (!value || typeof value !== 'object') return text(value);
  const level = value.level ? value.level[0].toUpperCase() + value.level.slice(1) : 'Unspecified';
  return value.rationale ? `${level} · ${value.rationale}` : level;
}

function list(items, parent) {
  const ul = element('ul', null, parent);
  for (const item of Array.isArray(items) ? items : [items]) element('li', text(item), ul);
}

function disclosure(title, value, parent) {
  const details = element('details', null, parent);
  element('summary', title, details);
  element('pre', JSON.stringify(value, null, 2), details);
  return details;
}

function fillCase() {
  const selected = cases.find(item => item.id === $('case').value);
  $('event').value = selected.event;
  $('ticker').value = selected.ticker;
  const date = selected.assessment_time;
  $('cutoff').value = date.replace(/(?:Z|[+-]\d\d:\d\d)$/, '');
  const offset = date.endsWith('Z') ? '+00:00' : date.slice(-6);
  if (![...$('zone').options].some(o => o.value === offset)) {
    const option = element('option', `UTC${offset} (fixed offset)`, $('zone'));
    option.value = offset;
  }
  $('zone').value = offset;
  tickerHelp();
}

function tickerHelp() {
  const supported = ['NVDA','AMD'].includes($('ticker').value.trim().toUpperCase());
  $('tickerHelp').textContent = supported
    ? 'Supported source examples: NVIDIA (NVDA) and AMD (AMD).'
    : 'No source adapter is configured for this ticker. A missing-evidence result is expected without local documents.';
}

function updateMethod() {
  const mode = $('mode').value;
  $('method').textContent = methodNames[mode];
  $('run').textContent = mode === 'preview' ? 'Preview evidence' : 'Investigate event';
  $('modeHelp').textContent = mode === 'preview'
    ? 'Extracts eligible source text without model calls. It does not assess impact.'
    : mode === 'single' ? 'One agent researches and drafts the assessment. Uses model API credit.'
    : 'Specialist agents research, draft and review. May take longer and use more API credit.';
}

function sourceName(ref) {
  const known = {
    'NVDA-8K-20250415': 'NVIDIA · Form 8-K · 15 Apr 2025',
    'AMD-8K-20250416': 'AMD · Form 8-K · 16 Apr 2025',
    'NVDA-8K-20220831': 'NVIDIA · Form 8-K · 31 Aug 2022',
    'NVDA-CFO-20250528': 'NVIDIA · CFO commentary · 28 May 2025'
  };
  const id = ref.evidence_id || '';
  const key = Object.keys(known).find(k => id.startsWith(k));
  return (ref.source_title || known[key] || id) + (ref.source_section ? ` · ${ref.source_section}` : '');
}

function sources(claim, parent) {
  const details = element('details', null, parent);
  element('summary', 'Read supporting passages', details);
  for (const ref of claim.evidence_refs || [claim]) {
    const a = element('a', sourceName(ref), details, 'source-link');
    if (/^https?:\/\//.test(ref.source_url || '')) {
      a.href = ref.source_url; a.target = '_blank'; a.rel = 'noopener noreferrer';
    }
    element('blockquote', ref.quote, details);
  }
  if (claim.financial_facts?.length) {
    element('p', 'Financial measures', details, 'hint');
    list(claim.financial_facts.map(f => `${f.measure}: ${f.currency === 'N/A' ? '' : f.currency + ' '}${f.value} ${f.unit} · ${f.period} · ${f.basis}`), details);
  }
}

function claimTrace(report, path, parent) {
  const link = report.narrative_links?.[path];
  if (!link?.claim_ids?.length) return;
  const line = element('div', null, parent, 'claim-links');
  element('span', link.basis === 'accepted_facts' ? 'Source facts: ' : 'Based on facts: ', line);
  link.claim_ids.forEach((id, index) => {
    if (index) element('span', ', ', line);
    const anchor = element('a', id, line);
    anchor.href = '#claim-' + encodeURIComponent(id);
  });
  if (link.assumptions?.length) {
    const assumptions = element('details', null, parent);
    element('summary', 'Assumptions behind this interpretation', assumptions);
    list(link.assumptions, assumptions);
  }
}

function linkedList(items, section, report, parent) {
  const ul = element('ul', null, parent);
  items.forEach((item, index) => {
    const li = element('li', text(item), ul);
    claimTrace(report, `${section}[${index}]`, li);
  });
}

function renderScenarios(report, parent) {
  const scenarios = report.scenarios || [];
  const observed = [...(report.observed_outcomes || []), ...scenarios.filter(s => s.kind === 'observed')];
  if (observed.length) {
    element('h3', 'Reported outcomes', parent);
    linkedList(observed, 'observed_outcomes', report, parent);
  }
  const conditional = scenarios.filter(s => s.kind !== 'observed');
  element('h3', 'Possible future effects', parent);
  if (!conditional.length) {
    element('p', 'No conditional scenarios were produced. The available evidence may be too limited.', parent, 'hint');
    return;
  }
  element('p', 'These are conditional hypotheses. Evidence strength is not a probability or a stock-price forecast.', parent, 'hint');
  if (conditional.some(s => s.kind !== 'conditional')) {
    element('p', 'Scenario classification needs review: this output does not explicitly distinguish future possibilities from reported outcomes.', parent, 'notice');
  }
  const wrap = element('div', null, parent, 'table-wrap');
  const table = element('table', null, wrap);
  const head = element('tr', null, element('thead', null, table));
  for (const title of ['Scenario & assumption', 'Possible effect', 'Timing & evidence', 'What would change this']) element('th', title, head).scope = 'col';
  const body = element('tbody', null, table);
  for (const [index, scenario] of conditional.entries()) {
    const row = element('tr', null, body);
    const first = element('td', null, row); first.dataset.label = 'Scenario & assumption';
    element('strong', scenario.label || 'Unstructured scenario', first);
    claimTrace(report, `scenarios[${index}]`, first);
    list(scenario.assumptions || ['Assumptions not provided'], first);
    const effect = element('td', null, row); effect.dataset.label = 'Possible effect';
    element('p', scenario.direction || text(scenario), effect);
    element('p', scenario.magnitude || 'Magnitude not established', effect, 'hint');
    const timing = element('td', null, row); timing.dataset.label = 'Timing & evidence';
    element('p', scenario.horizon || 'Timing unknown', timing);
    element('p', evidenceStrength(scenario.confidence), timing, 'hint');
    const change = element('td', null, row); change.dataset.label = 'What would change this';
    list(scenario.falsification_conditions || ['Not provided'], change);
  }
}

function render(report) {
  lastReport = report;
  const out = $('result'); out.replaceChildren(); out.setAttribute('aria-busy', 'false');
  const top = element('div', null, out, 'result-top');
  const title = element('div', null, top);
  element('p', report.mode === 'preview' ? 'SOURCE EXPLORER' : 'EVENT ASSESSMENT', title, 'eyebrow');
  element('h2', `${report.request.ticker} · ${report.mode === 'preview' ? 'Evidence preview' : 'Impact brief'}`, title);
  const actions = element('div', null, top, 'actions');
  const print = element('button', 'Print / save PDF', actions); print.onclick = () => window.print();
  const download = element('button', 'Download record', actions); download.onclick = downloadReport;
  element('p', statuses[report.status] || report.status, out, 'tag' + (/partial|failed|unavailable|insufficient/.test(report.status) ? ' warning' : ''));
  element('p', 'Information cutoff: ' + report.request.assessment_time, out, 'hint');
  const question = element('details', null, out);
  element('summary', 'Question assessed', question);
  element('p', report.request.event, question);
  const assessment = report.impact_assessment || {};
  const cards = element('div', null, out, 'summary-grid');
  for (const [key, label] of [['event_summary','What happened'], ['company_exposure','Company exposure']]) {
    if (assessment[key]) {
      const card = element('div', null, cards, 'summary-card');
      element('h3', label, card); element('p', assessment[key], card);
      claimTrace(report, key, card);
    }
  }
  if (assessment.confidence) {
    element('p', `Evidence strength: ${evidenceStrength(assessment.confidence)}`, out, 'confidence');
    claimTrace(report, 'confidence', out);
  }
  if (report.mode !== 'preview' && !report.narrative_links) element('p', 'Older report format: narrative-to-claim checks were not recorded for this output.', out, 'notice');
  if (report.mode === 'preview') element('p', 'This preview shows source passages only. Choose an AI assessment in Advanced settings to investigate possible business effects.', out, 'notice');
  if (!report.claims.length) {
    const message = report.error ? 'No completed assessment is available. Try the offline preview, or check the model connection and retry.'
      : report.status === 'retrieval_unavailable' ? 'Source retrieval is unavailable. Use a supported example or check the connection. Missing downloads do not establish that no announcement exists.'
      : 'No usable claims were found for this company and cutoff. Try a supported example, a later cutoff, or additional source retrieval.';
    element('p', message, out, 'notice');
  }
  const coverage = report.source_coverage || {};
  element('p', coverage.status === 'local_only' ? 'Coverage: registered local documents only.' : `Coverage: ${coverage.status || 'not recorded'}. Additional retrieval is limited; missing results do not establish absence of disclosures.`, out, 'hint');
  if (assessment.transmission_channels?.length) {
    element('h3', 'How the event could affect the business', out); linkedList(assessment.transmission_channels, 'transmission_channels', report, out);
  }
  if (report.mode !== 'preview') renderScenarios(report, out);
  if (report.uncertainties?.length) { element('h3', 'Key uncertainties', out); list(report.uncertainties, out);
    if (report.mode !== 'preview') element('p', 'Evidence gaps are model-reported and require source review.', out, 'hint'); }
  if (assessment.falsification_conditions?.length) { element('h3', 'What would change the assessment', out); linkedList(assessment.falsification_conditions, 'falsification_conditions', report, out); }
  element('h3', report.mode === 'preview' ? 'Eligible source passages' : 'Evidence behind the assessment', out);
  element('p', 'Citations passed mechanical checks. Read the original context before accepting a factual claim.', out, 'hint');
  for (const claim of report.claims) {
    const item = element('article', null, out, 'claim');
    if (claim.claim_id) {
      item.id = 'claim-' + encodeURIComponent(claim.claim_id);
      element('span', claim.claim_id, item, 'tag');
    }
    const excerpt = report.mode === 'preview' && claim.text.length > 320 ? claim.text.slice(0,320) + '…' : claim.text;
    element('p', excerpt, item); sources(claim, item);
  }
  if (report.brief_warnings?.length) {
    element('h3', 'Review before using this brief', out); list(report.brief_warnings, out);
  }
  const tech = element('details', null, out, 'technical');
  element('summary', 'Run details and checks', tech);
  const metrics = element('div', null, tech, 'metrics');
  for (const value of [`${report.metrics.elapsed_seconds}s`, `${report.metrics.model_calls} model calls`, `${report.metrics.eligible_documents} eligible source views`]) element('span', value, metrics);
  element('p', `Run ${report.run_id} · Accuracy not measured · Cost not priced`, tech, 'hint');
  for (const [label, value] of [['Source coverage', coverage], ['Verifier review', report.verifier], ['Rejected claims', report.rejected_claims], ['Withheld statements', report.withheld_statements || []], ['Evidence access and handoffs', report.evidence_access || {}], ['Run record', report.events]]) disclosure(label, value, tech);
  if (report.error) element('p', report.error, tech);
}

function downloadReport() {
  const url = URL.createObjectURL(new Blob([JSON.stringify(lastReport,null,2)], {type:'application/json'}));
  const a = element('a'); a.href = url; a.download = lastReport.run_id + '.json'; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 500);
}

async function requestJson(path, options) {
  const response = await fetch(path, options);
  const body = await response.json();
  if (!response.ok) throw new Error(body.error || 'Request failed. Please try again.');
  return body;
}

function progress(job) {
  $('busy').textContent = job.message;
  $('elapsed').textContent = `${job.elapsed_seconds || 0}s elapsed · Stages may repeat when a draft is revised.`;
  const stages = [['sources','Find eligible sources'], ['research','Research the event and exposure'], ['analysis','Prepare the assessment'], ['verification','Check the evidence']];
  const aliases = {planning:'research', checks:'verification', done:'verification'};
  const index = stages.findIndex(([key]) => key === (aliases[job.stage] || job.stage));
  $('steps').replaceChildren();
  stages.forEach(([,label],i) => element('li',label,$('steps'),i === index ? 'active' : i < index ? 'done' : ''));
}

$('case').onchange = fillCase;
$('ticker').oninput = tickerHelp;
$('mode').onchange = updateMethod;
$('form').onsubmit = async event => {
  event.preventDefault();
  $('error').hidden = true; $('run').disabled = true; $('progress').hidden = false;
  $('result').setAttribute('aria-busy', 'true');
  progress({stage:'sources',message:'Starting investigation'});
  try {
    const request = {event:$('event').value.trim(), ticker:$('ticker').value.trim().toUpperCase(), assessment_time:$('cutoff').value + $('zone').value, live_sources:$('liveSources').checked};
    const {job_id} = await requestJson('/api/jobs', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode:$('mode').value,request})});
    sessionStorage.setItem('activeInvestigation', job_id);
    await followJob(job_id);
  } catch (error) {
    $('error').textContent = error.message + ' If a run has started, refresh to reconnect before retrying.';
    $('error').hidden = false;
  } finally {
    $('run').disabled = false; $('progress').hidden = true; $('result').setAttribute('aria-busy','false');
  }
};

async function followJob(id) {
  for (;;) {
    const job = await requestJson('/api/jobs/' + id);
    progress(job);
    if (job.state === 'done') {
      sessionStorage.removeItem('activeInvestigation'); render(job.result);
      $('result').tabIndex = -1; $('result').focus({preventScroll:true});
      $('result').scrollIntoView({behavior:'smooth',block:'start'}); return;
    }
    if (job.state === 'failed') { sessionStorage.removeItem('activeInvestigation'); throw new Error(job.message); }
    await new Promise(resolve => setTimeout(resolve, 900));
  }
}

(async function initialize() {
  try {
    cases = await requestJson('/api/cases');
    for (const item of cases) element('option',item.title,$('case')).value = item.id;
    fillCase();
    const config = await requestJson('/api/config'); configured = config.configured;
    $('config').textContent = configured ? `Connected: ${config.model}. AI assessments use API credit.` : 'No model connected. Offline preview is ready.';
    for (const option of $('mode').options) if (option.value !== 'preview') option.disabled = !configured;
    updateMethod();
    const active = sessionStorage.getItem('activeInvestigation');
    if (active) {
      $('run').disabled = true; $('progress').hidden = false;
      try { await followJob(active); }
      catch (error) { sessionStorage.removeItem('activeInvestigation'); $('error').textContent = error.message; $('error').hidden = false; }
      finally { $('run').disabled = false; $('progress').hidden = true; }
    }
  } catch (error) {
    $('error').textContent = 'Could not load the demo. Check that the local server is running, then refresh.';
    $('error').hidden = false; $('run').disabled = true;
  }
})();

let printDetails = [];
window.addEventListener('beforeprint', () => {
  printDetails = [...document.querySelectorAll('.claim details')].filter(node => !node.open);
  printDetails.forEach(node => { node.open = true; });
});
window.addEventListener('afterprint', () => {
  printDetails.forEach(node => { node.open = false; }); printDetails = [];
});
