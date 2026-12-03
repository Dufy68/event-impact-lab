"""Bounded primary-source discovery with explicit coverage status."""
import datetime as dt
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit
from html.parser import HTMLParser

ROOT=Path(__file__).resolve().parent
LOCK=threading.Lock()
COMPANIES={'NVDA':1045810,'AMD':2488}
ALLOWED_HOSTS={'www.sec.gov','data.sec.gov','ir.amd.com','d18rn0p25nwr6d.cloudfront.net','s201.q4cdn.com'}

def ticker(value):
    value=str(value).strip().upper()
    if not re.fullmatch(r'[A-Z0-9][A-Z0-9.:-]{0,19}',value):raise ValueError('Invalid ticker format')
    return value

class TextParser(HTMLParser):
    def __init__(self):super().__init__();self.skip=0;self.parts=[]
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','head','ix:hidden'):self.skip+=1
    def handle_endtag(self,tag):
        if tag in ('script','style','head','ix:hidden') and self.skip:self.skip-=1
        if not self.skip and tag in ('p','div','tr','br'):self.parts.append(' ')
    def handle_data(self,data):
        if not self.skip:self.parts.append(data)

def fetch(url):
    host=urlsplit(url).hostname
    if urlsplit(url).scheme!='https' or host not in ALLOWED_HOSTS:raise ValueError('Source host is not registered')
    headers={'User-Agent':os.environ.get('SEC_USER_AGENT','EventImpactLab/0.2 Academic Research'),'Accept-Encoding':'identity'}
    for attempt in range(2):
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=12) as r:
                if urlsplit(r.geturl()).hostname not in ALLOWED_HOSTS:raise ValueError('Unregistered source redirect')
                data=r.read(5_000_001)
                if len(data)>5_000_000:raise ValueError('Source exceeds 5 MB limit')
                return data
        except urllib.error.HTTPError as e:
            if e.code in (429,500,502,503,504) and attempt==0:time.sleep(1);continue
            raise

def extract_pdf(raw):
    try:
        from pypdf import PdfReader
        return [p.extract_text() or '' for p in PdfReader(io.BytesIO(raw)).pages]
    except ImportError:
        python=Path(os.environ.get('PDF_PYTHON',str(Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3')))
        if not python.exists():raise RuntimeError('PDF extraction requires pypdf or PDF_PYTHON')
        code="import sys,io,json;from pypdf import PdfReader;print(json.dumps([p.extract_text() or '' for p in PdfReader(io.BytesIO(sys.stdin.buffer.read())).pages]))"
        result=subprocess.run([str(python),'-c',code],input=raw,capture_output=True,timeout=20,check=True)
        return json.loads(result.stdout)

def document(url,meta,download=fetch):
    raw=download(url);sha=hashlib.sha256(raw).hexdigest();directory=ROOT/'data/acquired';directory.mkdir(exist_ok=True)
    pdf=raw.startswith(b'%PDF');name=sha+('.pdf' if pdf else '.html');(directory/name).write_bytes(raw)
    if pdf:pages=extract_pdf(raw)
    else:
        parser=TextParser();parser.feed(raw.decode('utf-8',errors='replace'));pages=[' '.join(parser.parts)]
    docs=[]
    for i,page in enumerate(pages):
        clean=' '.join(page.split())
        # Every page retained in the archive. Searchable views are bounded chunks.
        for j in range(0,len(clean),5000):
            text=clean[j:j+5000]
            if len(text)<50:continue
            docs.append(dict(meta,id=meta['id']+'-p'+str(i+1)+'-'+str(j//5000+1),text=text,url=url,kind='primary_pdf_page' if pdf else 'primary_html_chunk',section=('PDF page ' if pdf else 'HTML section ')+str(i+1),snapshot='data/acquired/'+name,snapshot_sha256=sha,retrieved_at=dt.datetime.now(dt.timezone.utc).isoformat()))
    if not docs:raise ValueError('Source contained no extractable text')
    return docs

def sec_candidates(payload,cik,cutoff):
    if payload.get('cik') is not None and int(payload['cik'])!=cik:raise ValueError('SEC company identity mismatch')
    recent=payload.get('filings',{}).get('recent',{})
    if not isinstance(recent,dict):raise ValueError('Malformed SEC response')
    fields=['form','filingDate','accessionNumber','primaryDocument']
    arrays=[recent.get(f) for f in fields]
    if not all(isinstance(a,list) for a in arrays) or len({len(a) for a in arrays})!=1:raise ValueError('Malformed SEC columns')
    rows=[]
    for form,date,acc,path in zip(*arrays):
        if form not in ['8-K','10-K','10-Q','6-K','20-F']:continue
        dt.date.fromisoformat(date)
        if not re.fullmatch(r'[0-9-]+',acc) or not re.fullmatch(r'[A-Za-z0-9_.-]+',path):raise ValueError('Malformed SEC document identity')
        if dt.date.fromisoformat(date)>=dt.datetime.fromisoformat(cutoff.replace('Z','+00:00')).astimezone(dt.timezone.utc).date():continue
        rows.append({'id':'SEC-'+acc,'title':form+' filed '+date,'published_date':date,'category':'financials' if form in ['10-K','10-Q','20-F'] else 'disclosures','url':f'https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace("-","")}/{path}'})
    return sorted(rows,key=lambda x:x['published_date'],reverse=True)

def acquire(symbol,cutoff,categories=None,limit=2,download=fetch):
    symbol=ticker(symbol);categories=categories or ['disclosures','financials'];results=[];docs=[]
    if symbol not in COMPANIES:return {'status':'unsupported','providers':[],'documents':[],'message':'No primary-source adapter is configured for this ticker/market.'}
    if 'news' in categories:results.append({'provider':'news','status':'unsupported','message':'Event-news adapter not configured; coverage is incomplete.'})
    try:
        payload=json.loads(download(f'https://data.sec.gov/submissions/CIK{COMPANIES[symbol]:010d}.json'))
        candidates=sec_candidates(payload,COMPANIES[symbol],cutoff)
        candidates=[c for c in candidates if c['category'] in categories]
        failures=0
        for candidate in candidates[:limit]:
            try:docs+=document(candidate['url'],dict(candidate,ticker=symbol),download)
            except Exception as e:failures+=1;results.append({'provider':'sec_document','status':'unavailable','error_type':type(e).__name__})
        # Recent index + capped downloads do not establish exhaustive historical coverage.
        results.append({'provider':'sec_submissions','status':'partial','candidates_found':len(candidates),'downloaded_views':len(docs),'message':'Only recent submissions index searched; bounded downloads. Historical archive pages not traversed.'})
    except Exception as e:results.append({'provider':'sec_submissions','status':'unavailable','error_type':type(e).__name__})
    # Issuer-hosted source catalog is an explicit limited fallback, not exhaustive discovery.
    catalog=json.loads((ROOT/'data/documents.json').read_text())
    cutoff_date=dt.datetime.fromisoformat(cutoff.replace('Z','+00:00')).astimezone(dt.timezone.utc).date()
    def category(item):
        return 'financials' if 'CFO' in item['id'] else 'disclosures'
    fallback=[d for d in catalog if d.get('ticker')==symbol and category(d) in categories and dt.date.fromisoformat(d['published_date'])<cutoff_date]
    for item in sorted(fallback,key=lambda d:d['published_date'],reverse=True)[:limit]:
        try:
            meta={k:item[k] for k in ['id','ticker','title','published_date']};meta['category']=category(item)
            docs+=document(item['url'],meta,download)
            results.append({'provider':'issuer_catalog','status':'partial','source_id':item['id'],'message':'Configured issuer document downloaded; catalog coverage only.'})
        except Exception as e:results.append({'provider':'issuer_catalog','status':'unavailable','source_id':item['id'],'error_type':type(e).__name__})
    unique={d['id']:d for d in docs}
    status='partial' if unique else 'unavailable' if any(x['status']=='unavailable' for x in results) else 'no_results'
    return {'status':status,'providers':results,'documents':list(unique.values()),'message':'Bounded discovery; no result does not establish absence of disclosures.'}
