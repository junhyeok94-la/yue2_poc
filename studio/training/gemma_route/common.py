"""Local-only evaluation helpers for the frozen music-tools-v2 split."""
import hashlib,json,os,sys,subprocess,time
from pathlib import Path
from contextlib import contextmanager
import requests

ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'runtime/gemma-tools'),str(ROOT/'studio')]
DATA=ROOT/'outputs/training/music-tools-v2'
OUT=ROOT/'outputs/training/gemma-route-v2'
OUT.mkdir(parents=True,exist_ok=True)
SERVER=Path(os.environ["LOCALAPPDATA"])/"Programs/Ollama/lib/ollama/llama-server.exe"
API="http://127.0.0.1:17962"
MODEL='gemma4:12b'
ROUTES=('lyrics','production','both','none')
def read(file):
    return list(map(json.loads,file.read_text("utf8").splitlines()))
def write(file,obj):
    file.write_text(json.dumps(obj,ensure_ascii=False,indent=2),"utf8")
def check():
    h=hashlib.sha256()
    for k in ['train','validation','test','cases']:
        h.update((DATA/(k+'.jsonl')).read_bytes())
    assert h.hexdigest()==(DATA/'baseline.sha256').read_text('ascii')
    return h.hexdigest()

def historical_decision(record,prediction):
    # The original hybrid comparison used the decision owner frozen in baseline.jsonl.
    # Do not replay it through the newer model-first router.
    who=record['planner']
    assert who in ('rule','model')
    return (record['app'] if who=='rule' else prediction),who
def weights():
    info=requests.post("http://127.0.0.1:11434/api/show",json={"model":MODEL},timeout=15).json()
    assert info['details']['family']=='gemma4'
    return Path(next(z[5:].strip() for z in info['modelfile'].splitlines() if z.startswith('FROM ')))
def post(path,data):
    r=requests.post(API+path,json=data,timeout=180)
    if not r.ok:raise RuntimeError((r.status_code,r.text[:450]))
    return r.json()
@contextmanager
def server(label,gpu=False,adapter=None):
    import socket
    with socket.socket() as s:
        s.bind(('127.0.0.1',17962))
    cmd=[str(SERVER),'-m',str(weights()),'--host','127.0.0.1','--port','17962','-c','12288' if adapter else '1024','-np','1',
         '-ngl','99' if gpu else '0','--no-warmup','--jinja','--reasoning','off']
    if adapter:cmd+=['--lora',str(adapter),'--lora-init-without-apply']
    env=os.environ.copy()
    cuda=SERVER.parent/'cuda_v13'
    if gpu:
        env.update(GGML_BACKEND_PATH=str(cuda/'ggml-cuda.dll'),PATH=str(cuda)+';'+str(SERVER.parent)+';'+env["PATH"])
    with (OUT/(label+'.log')).open('w') as f:
        p=subprocess.Popen(cmd,stdout=f,stderr=f,creationflags=subprocess.CREATE_NO_WINDOW,cwd=SERVER.parent,env=env)
        try:
            for _ in range(420):
                if p.poll() is not None:raise RuntimeError(f'Server exited: {p.returncode}. Read {label}.log')
                try:
                    if requests.get(API+'/health',timeout=2).ok:break
                except requests.ConnectionError:pass
                time.sleep(1)
            else:raise TimeoutError(label)
            yield
        finally:
            if p.poll() is None:
                p.terminate()
                p.wait(timeout=15)

def template(msg):
    return post('/apply-template',dict(messages=msg,add_generation_prompt=True,chat_template_kwargs={'enable_thinking':False}))['prompt']
def tokenize(s):
    return post('/tokenize',dict(content=s,add_special=False,parse_special=True))['tokens']
if __name__=='__main__':
    print('Frozen',check())
    with server('tokenize'):
        def encode(prompt):
            return tokenize(template(prompt))
        prompt=read(DATA/'train.jsonl')[0]['messages'][:2]
        print(repr(template(prompt)[-105:]))
        for label in ROUTES:
            suffix=json.dumps({'route':label})
            print(label,tokenize(suffix),tokenize(template(prompt)+suffix)[-12:])
        for split in ('train','validation'):
            rows=[encode(r['messages'][:2]) for r in read(DATA/(split+'.jsonl'))]
            print(split,len(rows),min(map(len,rows)),max(map(len,rows)))
            write(OUT/(split+'.tokens.json'),rows)
        write(OUT/'tokenizer.json',dict(data=check(),base=weights().name,
              labels={r:tokenize(json.dumps({'route':r})) for r in ROUTES}))
