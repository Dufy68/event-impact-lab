"""Rebuild the corpus from downloaded primary PDFs. Run with a Python that has pypdf."""
from pathlib import Path
import datetime as dt
import hashlib
import json
import re
from pypdf import PdfReader
ROOT=Path(__file__).resolve().parent
SOURCES=[
 ('nvda_2025_8k.pdf','NVDA-8K-20250415','NVDA','2025-04-15','NVIDIA H20 export license disclosure','https://d18rn0p25nwr6d.cloudfront.net/CIK-0001045810/9e6e2d94-83a7-465c-8a94-982d82e3e9e7.pdf'),
 ('amd_2025_8k.pdf','AMD-8K-20250416','AMD','2025-04-16','AMD MI308 export license disclosure','https://ir.amd.com/financial-information/sec-filings/content/0000002488-25-000039/0000002488-25-000039.pdf'),
 ('nvda_2022_8k.pdf','NVDA-8K-20220831','NVDA','2022-08-31','NVIDIA A100 H100 export license disclosure','https://d18rn0p25nwr6d.cloudfront.net/CIK-0001045810/8f8f4eb1-7042-47c0-8039-be3a8088099e.pdf'),
 ('nvda_2025_results.pdf','NVDA-CFO-20250528','NVDA','2025-05-28','NVIDIA H20 realized charge and revenue update','https://s201.q4cdn.com/141608511/files/doc_financials/2026/Q126/Q1FY26-CFO-Commentary.pdf')
]
def build():
 docs=[];manifest=[]
 for filename,id,ticker,date,title,url in SOURCES:
  source=ROOT/'data/sources'/filename
  raw=source.read_bytes();reader=PdfReader(source)
  # Complete relevant page; line breaks normalized only. Raw PDF remains authoritative.
  text=re.sub(r'\s+',' ',reader.pages[1].extract_text()).strip()
  docs.append(dict(id=id,ticker=ticker,title=title,published_date=date,url=url,section='PDF page 2',page=2,kind='primary_pdf_page',text=text,snapshot='data/sources/'+filename,snapshot_sha256=hashlib.sha256(raw).hexdigest()))
  manifest.append(dict(filename=filename,url=url,sha256=hashlib.sha256(raw).hexdigest(),pages=len(reader.pages),publication_date=date,publication_time_precision='date_only',retrieved_at=dt.datetime.now(dt.timezone.utc).isoformat(),scope='Full PDF archived; page 2 exposed to agents. Retrieval timestamp describes this import, not the historical publication.'))
 (ROOT/'data/documents.json').write_text(json.dumps(docs,indent=2))
 (ROOT/'data/sources/manifest.json').write_text(json.dumps(manifest,indent=2))
 print('Imported',len(docs),'original PDF pages')
if __name__=='__main__':build()
