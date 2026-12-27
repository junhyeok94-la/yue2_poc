"""Download pinned GGUF components for audio.cpp v0.8.1, verify size and SHA-256."""
import concurrent.futures as cf,hashlib,json,requests,time,threading
from pathlib import Path
repo='audio-cpp/MiniMax-Music3-GGUF'
rev='46fe77f8bb395ccdbe797d784225f7b84866e7ce'
out=Path(__file__).resolve().parents[2]/'models/minimax-music3'
out.mkdir(parents=True,exist_ok=True)
files=['language_model_q4_0.gguf','transformer_q4_0.gguf','rvq_depth_decoder_q8_0.gguf','vocoder.gguf','condition_encoder.gguf','config.json','tokenizer/tokenizer.json','tokenizer/tokenizer_config.json','LICENSE','README.md']+['config/'+x+'.json' for x in ('condition_encoder','language_model','rvq_depth_decoder','transformer','vocoder')]
r=requests.get(f'https://huggingface.co/api/models/{repo}/revision/{rev}?blobs=true',timeout=30)
r.raise_for_status()
spec=r.json()
assert spec['sha']==rev
meta={f['rfilename']:f for f in spec['siblings']}
(out/'manifest.json').write_text(json.dumps(dict(repo=repo,revision=rev,files=[meta[k] for k in files]),indent=2))
def fetch(k):
    path=out/k
    path.parent.mkdir(exist_ok=True)
    tmp=path.with_suffix(path.suffix+'.part')
    size=meta[k]['size']
    def check(p):
        if not p.exists() or p.stat().st_size!=size:return False
        if 'lfs' not in meta[k]:return True
        h=hashlib.sha256()
        with p.open('rb') as f:
            for b in iter(lambda:f.read(4194304),b''):h.update(b)
        return h.hexdigest()==meta[k]['lfs']['sha256']
    if check(path):return
    for attempt in range(7):
        try:
            offset=tmp.stat().st_size if tmp.exists() else 0
            if offset>=size:offset=0
            headers={'Range':f'bytes={offset}-'} if offset else {}
            with requests.get(f'https://huggingface.co/{repo}/resolve/{rev}/{k}?download=true&attempt={attempt}',stream=True,headers=headers,timeout=(20,80)) as resp:
                if resp.status_code not in (200,206):raise ValueError('HTTP '+str(resp.status_code))
                if resp.status_code==200:offset=0
                if offset:assert resp.headers['Content-Range'].startswith(f'bytes {offset}-')
                with tmp.open('ab' if offset else 'wb') as fd:
                    for b in resp.iter_content(1024*1024):
                        fd.write(b)
                        if fd.tell()//500000000!=(fd.tell()-len(b))//500000000:print(k,fd.tell(),flush=True)
            if not check(tmp):raise ValueError('size or hash mismatch')
            tmp.replace(path)
            print('ready',k,flush=True)
            return
        except Exception as exc:
            print('retry',k,attempt,type(exc).__name__,str(exc)[:22],flush=True)
            time.sleep(2+attempt*2)
    raise RuntimeError(k)
with cf.ThreadPoolExecutor(5) as pool:list(pool.map(fetch,files))
