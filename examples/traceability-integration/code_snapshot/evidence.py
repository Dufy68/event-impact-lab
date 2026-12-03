"""Financial meaning checks and normalized passage matching; not semantic proof."""
import re
import unicodedata
from decimal import Decimal

SCALE={'':Decimal(1),'thousand':Decimal(1000),'million':Decimal(10)**6,'billion':Decimal(10)**9,'trillion':Decimal(10)**12}
PERCENT=re.compile(r'(-?\d[\d,]*(?:\.\d+)?)\s*(?:%|percent\b)',re.I)
MONEY=re.compile(r'(?:(USD|HKD|CNY|EUR|US\$|HK\$|\$|€|¥)\s*)?(-?\d[\d,]*(?:\.\d+)?)\s*(thousand|million|billion|trillion)?\b',re.I)

def normalized(text):
    text=unicodedata.normalize('NFKC',text)
    return ' '.join(text.translate(str.maketrans({'’':"'",'‘':"'",'“':'"','”':'"','–':'-','—':'-'})).split())

def money_mentions(text,default_currency='USD'):
    out=[]
    for m in MONEY.finditer(text):
        # Ignore dates, product IDs, standalone counts and fiscal-year identifiers.
        if m.start()>0 and text[m.start()-1].isalnum():continue
        symbol,value,unit=m.groups()
        if not symbol and not unit:continue
        currency={'$':default_currency,'US$':'USD','HK$':'HKD','€':'EUR','¥':'CNY'}.get(symbol or '',(symbol or default_currency).upper())
        amount=Decimal(value.replace(',',''))*SCALE[(unit or '').lower()]
        out.append({'amount':str(amount),'currency':currency,'unit':(unit or 'base').lower(),'surface':m.group(0)})
    return out

def financial_checks(claim,passages,default_currency='USD'):
    """Compare normalized amounts, preserving currencies. Units may be equivalent."""
    found=money_mentions(claim['text'],default_currency)
    source=money_mentions(passages,default_currency)
    pairs={(Decimal(x['amount']),x['currency']) for x in source}
    errors=[]
    for amount in found:
        if (Decimal(amount['amount']),amount['currency']) not in pairs:errors.append('Amount or currency absent from cited passages: '+amount['surface'])
    facts=claim.get('financial_facts',[])
    if not isinstance(facts,list):return ['financial_facts must be a list'],found
    for fact in facts:
        if not isinstance(fact,dict):errors.append('Malformed financial fact');continue
        if not all(k in fact for k in ['measure','value','currency','unit','period','basis']):errors.append('Financial fact is missing measure/value/currency/unit/period/basis');continue
        try:
            unit=str(fact['unit']).lower()
            currency=str(fact['currency']).upper()
            value=Decimal(str(fact['value']))
            if unit in ('percent','%'):
                percentages={Decimal(m.group(1).replace(',','')) for m in PERCENT.finditer(passages)}
                if currency not in ('N/A','NONE') or value not in percentages:errors.append('Structured percentage is not supported by cited passages')
            else:
                amount=value*(Decimal(1) if unit in ('base','per share') else SCALE[unit])
                if (amount,currency) not in pairs:errors.append('Structured financial amount/currency is not supported by cited passages')
        except Exception:errors.append('Invalid structured financial value/unit')
        basis=fact['basis']
        if basis not in ['estimated','actual','potential','pro_forma','unknown']:errors.append('Invalid financial basis')
        # Conservatively reject only clear contradictions in the supporting passage.
        if basis=='actual' and re.search(r'expected to include|expects.*may result|potential sales',passages,re.I) and not re.search(r'\bincurred\b|\brecorded\b',passages,re.I):errors.append('Actual amount conflicts with forward-looking supporting passage')
        if fact['measure'] in ['charge','inventory_charge'] and re.search(r'potential sales',passages,re.I) and not re.search(r'\bcharge',passages,re.I):errors.append('A potential-sales figure has been labelled a charge')
    return errors,found

SCENARIO_FIELDS=('label','assumptions','direction','magnitude','horizon','confidence','falsification_conditions','evidence_ids')
BRIEF_FIELDS=('event_summary','company_exposure','transmission_channels','confidence','falsification_conditions')
def brief_checks(brief,seen):
    warnings=[]
    if not brief.get('claims'):return warnings
    for field in BRIEF_FIELDS:
        if not brief.get(field):warnings.append('Missing brief field: '+field)
    confidence=brief.get('confidence')
    if not isinstance(confidence,dict) or confidence.get('level') not in ['low','medium','high'] or not confidence.get('rationale'):warnings.append('Confidence needs an evidence-strength level and rationale')
    scenarios=brief.get('scenarios',[])
    if not isinstance(scenarios,list) or not 2<=len(scenarios)<=3:warnings.append('A supported brief needs two or three conditional scenarios')
    else:
        for i,scenario in enumerate(scenarios):
            if not isinstance(scenario,dict):warnings.append('Scenario '+str(i+1)+' is not structured');continue
            if scenario.get('kind')!='conditional':warnings.append('Scenario '+str(i+1)+' is not identified as an unresolved conditional scenario')
            for field in SCENARIO_FIELDS:
                if not scenario.get(field):warnings.append('Scenario '+str(i+1)+' missing '+field)
            refs=scenario.get('evidence_ids',[])
            if not isinstance(refs,list) or any(not isinstance(x,str) or x not in seen for x in refs):warnings.append('Scenario '+str(i+1)+' references unread evidence')
    for claim in brief.get('claims',[]):
        if isinstance(claim,dict) and money_mentions(str(claim.get('text',''))) and not claim.get('financial_facts'):warnings.append('A financial claim is missing structured measure, period and basis')
    return warnings
