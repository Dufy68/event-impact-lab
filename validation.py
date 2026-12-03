"""Mechanical claim checks and a fail-closed link gate for the displayed assessment.

References establish provenance, not semantic entailment. Interpretations still
need source review. Factual summaries are composed only from accepted claim text.
"""
import re
from collections import Counter

from evidence import normalized, financial_checks


def validate_claims(brief, store, role=None):
    claims = brief.get('claims', [])
    if not isinstance(claims, list):
        return [], [{'claim': None, 'reason': 'Claims must be a list'}]
    ids = [claim.get('claim_id', f'C{i + 1}') if isinstance(claim, dict) else None
           for i, claim in enumerate(claims)]
    counts = Counter(value for value in ids if isinstance(value, str))
    accepted, rejected = [], []
    for claim, claim_id in zip(claims, ids):
        reasons, linked = [], []
        if not isinstance(claim, dict) or not isinstance(claim.get('text'), str) or not claim['text'].strip():
            rejected.append({'claim': claim, 'reason': 'Malformed claim'})
            continue
        if not isinstance(claim_id, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_.:-]{0,79}', claim_id):
            reasons.append('Invalid claim_id')
        elif counts[claim_id] != 1:
            reasons.append('Duplicate claim_id; all ambiguous copies rejected')
        refs = claim.get('evidence_refs', [{'evidence_id': claim.get('evidence_id'), 'quote': claim.get('quote')}])
        if not isinstance(refs, list) or not 1 <= len(refs) <= 4:
            reasons.append('One to four evidence passages are required')
        else:
            for ref in refs:
                if not isinstance(ref, dict) or not isinstance(ref.get('evidence_id'), str):
                    reasons.append('Malformed evidence reference')
                    break
                doc, quote = store.allowed.get(ref['evidence_id']), ref.get('quote', '')
                if not doc:
                    reasons.append('Evidence is unavailable or ineligible')
                    break
                if not isinstance(quote, str) or len(quote.strip()) < 15 or normalized(quote) not in normalized(doc['text']):
                    reasons.append('Quotation missing or not in document')
                    break
                route = store.access_route(role, doc['id'], quote)
                if not route:
                    reasons.append('This role neither read nor received the cited passage')
                    break
                linked.append(dict(ref, source_title=doc.get('title', doc['id']),
                                   source_url=doc['url'], source_kind=doc['kind'],
                                   source_section=doc.get('section'),
                                   snapshot_sha256=doc.get('snapshot_sha256'), access_route=route))
        amounts = []
        if not reasons:
            errors, amounts = financial_checks(claim, ' '.join(ref['quote'] for ref in linked))
            reasons.extend(errors)
        if reasons:
            rejected.append({'claim': claim, 'claim_id': claim_id, 'reason': '; '.join(reasons)})
        else:
            first = linked[0]
            accepted.append(dict(claim, claim_id=claim_id,
                                 claim_id_origin='model' if 'claim_id' in claim else 'assigned_for_legacy_claim',
                                 evidence_id=first['evidence_id'], quote=first['quote'],
                                 source_url=first['source_url'], source_kind=first['source_kind'],
                                 source_section=first['source_section'], evidence_refs=linked,
                                 detected_financial_amounts=amounts,
                                 support_status='mechanical_link_only_human_review_required'))
    return accepted, rejected


class LinkError(ValueError):
    pass


def strings(value):
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return ' '.join(strings(item) for item in value)
    if isinstance(value, dict):
        return ' '.join(strings(item) for key, item in value.items()
                        if key not in ('claim_ids', 'evidence_ids'))
    return ''


def link_assessment(brief, accepted):
    """Return display fields, links and withheld blocks without rewriting the draft."""
    facts = {claim['claim_id']: claim for claim in accepted}
    links, withheld = {}, []
    output = {key: None for key in ('event_summary', 'company_exposure', 'confidence')}
    output.update(transmission_channels=[], falsification_conditions=[], observed_outcomes=[],
                  scenarios=[], uncertainties=[])

    def refs(block):
        ids = block.get('claim_ids') if isinstance(block, dict) else None
        if not isinstance(ids, list) or not ids or any(not isinstance(x, str) for x in ids):
            raise LinkError('Requires nonempty claim_ids')
        if len(set(ids)) != len(ids) or any(x not in facts for x in ids):
            raise LinkError('References rejected, unknown or duplicate claim IDs')
        return ids

    def record(path, ids, basis):
        links[path] = {'claim_ids': ids, 'basis': basis}

    def reject(path, block, error):
        withheld.append({'section': path, 'reason': str(error), 'draft': block})

    def check_numbers(block, ids):
        errors, _ = financial_checks({'text': strings(block)}, ' '.join(facts[x]['text'] for x in ids))
        if errors:
            raise LinkError('; '.join(errors))

    for key in ('event_summary', 'company_exposure'):
        block = brief.get(key)
        if not block:
            continue
        try:
            ids = refs(block)
            # Never display the model's independent factual paraphrase.
            output[key] = ' '.join(facts[x]['text'] for x in ids)
            record(key, ids, 'accepted_facts')
        except LinkError as error:
            reject(key, block, error)

    for key in ('transmission_channels', 'falsification_conditions'):
        entries = brief.get(key, [])
        if not isinstance(entries, list):
            reject(key, entries, LinkError('Expected a list'))
            continue
        for index, block in enumerate(entries):
            path = f'{key}[{index}]'
            try:
                ids = refs(block)
                if not isinstance(block.get('text'), str) or not block['text'].strip():
                    raise LinkError('Interpretation needs text')
                if key == 'transmission_channels':
                    assumptions = block.get('assumptions')
                    if not isinstance(assumptions, list) or not assumptions or any(not isinstance(x, str) for x in assumptions):
                        raise LinkError('Business mechanism needs explicit assumptions')
                check_numbers(block, ids)
                position = len(output[key])
                output[key].append(block['text'])
                record(f'{key}[{position}]', ids, 'conditional_interpretation')
                if key == 'transmission_channels':
                    links[f'{key}[{position}]']['assumptions'] = block['assumptions']
            except LinkError as error:
                reject(path, block, error)

    block = brief.get('confidence')
    if block:
        try:
            ids = refs(block)
            if block.get('level') not in ('low', 'medium', 'high') or not isinstance(block.get('rationale'), str) or not block['rationale'].strip():
                raise LinkError('Confidence needs a level and rationale')
            check_numbers(block, ids)
            output['confidence'] = {key: block[key] for key in ('level', 'rationale')}
            record('confidence', ids, 'model_assessment_of_evidence')
        except LinkError as error:
            reject('confidence', block, error)

    observed = brief.get('observed_outcomes', [])
    scenarios = brief.get('scenarios', [])
    if not isinstance(observed, list):
        reject('observed_outcomes', observed, LinkError('Expected a list'))
        observed = []
    if not isinstance(scenarios, list):
        reject('scenarios', scenarios, LinkError('Expected a list'))
        scenarios = []
    observed = observed + [block for block in scenarios if isinstance(block, dict) and block.get('kind') == 'observed']
    for index, block in enumerate(observed):
        try:
            ids = refs(block)
            position = len(output['observed_outcomes'])
            output['observed_outcomes'].append(' '.join(facts[x]['text'] for x in ids))
            record(f'observed_outcomes[{position}]', ids, 'accepted_facts')
        except LinkError as error:
            reject(f'observed_outcomes[{index}]', block, error)
    for index, block in enumerate(scenarios):
        if isinstance(block, dict) and block.get('kind') == 'observed':
            continue
        try:
            ids = refs(block)
            if block.get('kind') != 'conditional':
                raise LinkError('Scenario must identify an unresolved conditional possibility')
            for key in ('label', 'direction', 'magnitude', 'horizon'):
                if not isinstance(block.get(key), str) or not block[key].strip():
                    raise LinkError('Scenario missing ' + key)
            for key in ('assumptions', 'falsification_conditions'):
                if not isinstance(block.get(key), list) or not block[key] or any(not isinstance(x, str) for x in block[key]):
                    raise LinkError('Scenario missing ' + key)
            confidence = block.get('confidence')
            if not isinstance(confidence, dict) or confidence.get('level') not in ('low', 'medium', 'high') or not isinstance(confidence.get('rationale'), str) or not confidence['rationale'].strip():
                raise LinkError('Scenario confidence is malformed')
            check_numbers(block, ids)
            # Derive source IDs from accepted facts, never from independent model references.
            sources = sorted({ref['evidence_id'] for x in ids for ref in facts[x]['evidence_refs']})
            extra = block.get('evidence_ids', sources)
            if not isinstance(extra, list) or any(x not in sources for x in extra):
                raise LinkError('Scenario sources are outside its accepted claims')
            clean = {key: block[key] for key in ('kind', 'label', 'assumptions', 'direction', 'magnitude',
                                                'horizon', 'confidence', 'falsification_conditions')}
            position = len(output['scenarios'])
            output['scenarios'].append(dict(clean, claim_ids=ids, evidence_ids=sources))
            record(f'scenarios[{position}]', ids, 'conditional_hypothesis')
        except LinkError as error:
            reject(f'scenarios[{index}]', block, error)

    uncertainties = brief.get('uncertainties', [])
    if not isinstance(uncertainties, list):
        reject('uncertainties', uncertainties, LinkError('Expected a list'))
    else:
        for index, gap in enumerate(uncertainties):
            if not isinstance(gap, str):
                reject(f'uncertainties[{index}]', gap, LinkError('Evidence gap must be text'))
            elif not facts:
                # With no accepted factual basis, expose only a harness-generated gap.
                continue
            else:
                try:
                    check_numbers(gap, list(facts))
                    output['uncertainties'].append(gap)
                except LinkError as error:
                    reject(f'uncertainties[{index}]', gap, error)
    if not facts:
        output['uncertainties'] = ['No factual claims passed the evidence checks for this request.']
    return output, links, withheld
