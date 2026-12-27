"""Separate the music generators and render each automatic take through the same RVC."""
from auto_compare import D,cli,run,source
import numpy as np
from scipy.signal import resample_poly
from pathlib import Path
import base64,io,json,sys
import soundfile as sf
from urllib.request import Request,urlopen

def separate(name):
    folder=D/name
    folder.mkdir(exist_ok=True)
    x,sr=sf.read(D/(name+'.wav'),always_2d=True)
    sf.write(folder/'input.wav',resample_poly(x,44100,sr),44100)
    run(name+'-separate',[cli,'--task','sep','--family','bs_roformer','--model',
        'models/voice/bs-roformer-ep368-q8_0.gguf','--audio',str(folder/'input.wav'),
        '--out-dir',str(folder),'--backend','cuda','--threads','6','--log'])
    return folder/'vocals.wav'

def convert(name,path):
    x,h=sf.read(path,always_2d=True)
    x=resample_poly(x.mean(1),16000,h)
    result=np.zeros(round(len(x)*2.5))
    # Server accepts at most 30 s. Overlap with 0.5 s of context on each side.
    stride=16000*24
    for a in range(0,len(x),stride):
        b=min(a+stride,len(x))
        start=max(0,a-8000)
        buf=io.BytesIO()
        sf.write(buf,x[start:b+8000],16000,format='WAV')
        req=Request('http://127.0.0.1:7881/audio',json.dumps({'wav':base64.b64encode(buf.getvalue()).decode()}).encode(),{'Content-Type':'application/json'})
        with urlopen(req,timeout=180) as r:
            y,sr=sf.read(io.BytesIO(base64.b64decode(json.load(r)['wav'])))
        assert sr==40000
        lo=int(2.5*max(0,a-3200))
        hi=min(len(result),round(b*2.5),len(y)+round(2.5*start))
        samples=y[lo-int(2.5*start):hi-int(2.5*start)]
        fade=np.ones(len(samples))
        if a:fade[:8000]=np.linspace(0,1,8000)
        result[lo:hi]=result[lo:hi]*(1-fade)+samples*fade
    sf.write(D/(name+'-rvc.wav'),result,40000)
    print(name,len(result)/40000,flush=True)

if __name__=='__main__':
    for name in sys.argv[1:]:
        convert(name,separate(name) if name in ('yue','ace') else D/(name+'.wav'))

