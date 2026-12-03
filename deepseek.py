"""DeepSeek launcher. Reuses a local credential file without copying its secret."""
import argparse
import json
import os
from pathlib import Path
import runpy
import urllib.error
import urllib.request

ROOT=Path(__file__).resolve().parent
CONFIG=ROOT/'deepseek.local.json'
BASE='https://api.deepseek.com'

def read_key(path):
    for line in Path(path).read_text().splitlines():
        key,sep,value=line.strip().removeprefix('export ').partition('=')
        if sep and key.strip()=='DEEPSEEK_API_KEY':
            value=value.strip()
            if value[:1] in ('"',"'") and value[-1:]==value[:1]:value=value[1:-1]
            if value:return value
    raise ValueError('DEEPSEEK_API_KEY is missing or empty in the selected local file.')

def configure(config=None):
    if config is None:
        config=json.loads(CONFIG.read_text()) if CONFIG.exists() else {}
    if config.get('key_file'):
        key=read_key((ROOT/config['key_file']).resolve())
    else:
        key=os.environ.get('DEEPSEEK_API_KEY') or os.environ.get('LLM_API_KEY')
    if not key:
        raise ValueError('Set DEEPSEEK_API_KEY locally, or provide an ignored deepseek.local.json with key_file and model.')
    os.environ['LLM_API_KEY']=key
    os.environ['LLM_BASE_URL']=BASE
    os.environ['LLM_MODEL']=config.get('model') or os.environ.get('LLM_MODEL','deepseek-flash')
    os.environ['LLM_TOKEN_FIELD']='max_tokens'
    os.environ['LLM_JSON_MODE']='1'
    os.environ['LLM_THINKING_MODE']='disabled'
    os.environ.setdefault('LLM_MAX_OUTPUT_TOKENS','3500')
    return config

def models(key_file=None):
    key=read_key(key_file) if key_file else os.environ.get('DEEPSEEK_API_KEY') or os.environ.get('LLM_API_KEY')
    if not key:raise ValueError('Set DEEPSEEK_API_KEY locally or supply --key-file.')
    req=urllib.request.Request(BASE+'/models',headers={'Authorization':'Bearer '+key})
    try:
        with urllib.request.urlopen(req,timeout=25) as response:
            return [m['id'] for m in json.load(response).get('data',[]) if isinstance(m.get('id'),str)]
    except urllib.error.HTTPError as exc:raise RuntimeError('DeepSeek model-list request returned HTTP '+str(exc.code)) from None
    except urllib.error.URLError:raise RuntimeError('Could not connect to DeepSeek model list.') from None

def main():
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['models','single','multi','serve'])
    p.add_argument('--key-file')
    args=p.parse_args()
    if args.action=='models':
        print(json.dumps({'available_models':models((ROOT/args.key_file).resolve() if args.key_file else None)}));return
    configure()
    if args.action=='serve':runpy.run_path(str(ROOT/'server.py'),run_name='__main__');return
    from lab import Harness, load
    result=Harness(load('cases.json')[0]).run(args.action)
    print(json.dumps({'run_id':result['run_id'],'mode':result['mode'],'status':result['status'],'error':result['error'],'claims':len(result['claims']),'rejected':len(result['rejected_claims']),'seconds':result['metrics']['elapsed_seconds'],'model_calls':result['metrics']['model_calls'],'usage':result['metrics']['usage']}))
if __name__=='__main__':main()
