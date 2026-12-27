"""Prepare anonymized, gain-only matched WAV copies. Keep mapping stable across restarts."""
from pathlib import Path
import hashlib,json,os,secrets
import numpy as np
import soundfile as sf
import soxr
import pyloudnorm as pyln
from generate import OUT,seeds,ref
from scipy.signal import resample_poly

RATE=44100
KEY=OUT/'private-key.json'
TARGET=OUT/'listening'
def peak(y):
    return 20*np.log10(max(1e-10,np.max(np.abs(resample_poly(y,4,1,axis=0)))))
def read(f):
    y,h=sf.read(f,dtype='float32',always_2d=True)
    if h!=RATE:y=soxr.resample(y,h,RATE,quality='VHQ')
    if y.shape[1]==1:y=np.repeat(y,2,axis=1)
    assert y.shape[1]==2 and np.isfinite(y).all()
    return y
def prepare():
    TARGET.mkdir(exist_ok=True,parents=True)
    tracks=[]
    meter=pyln.Meter(RATE)
    for family in ('minimax','yue2'):
        for i in range(1,4):
            base=OUT/family/str(i)
            meta=json.loads((base/'record.json').read_text(encoding='utf8'))
            assert meta['seed']==seeds[i-1] and meta['family']==family
            assert all(meta[k]==ref['input'][k] for k in ['lyrics','style'])
            assert hashlib.sha256((base/'audio.wav').read_bytes()).hexdigest()==meta['sha256']
            y=read(base/'audio.wav')
            lufs=float(meter.integrated_loudness(y))
            assert np.isfinite(lufs)
            tracks.append(dict(family=family,number=i,seed=meta['seed'],digest=meta['sha256'],lufs=lufs,
                               dbtp=float(peak(y)),duration=len(y)/RATE,wall=meta['wall']))
    assert len({t['digest'] for t in tracks})==6
    goal=round(min([-16.0]+[t['lufs']-t['dbtp']-1.15 for t in tracks]),2)
    if KEY.exists():
        old=json.loads(KEY.read_text(encoding='utf8'))
        assert {t['digest'] for t in tracks}=={t['digest'] for t in old['tracks']},'Choose a new folder for a new blind session'
        data=old
    else:
        secrets.SystemRandom().shuffle(tracks)
        data={'id':secrets.token_hex(10),'target':goal,'tracks':tracks}
    for letter,t in zip('ABCDEF',data['tracks']):
        y=read(OUT/t['family']/str(t['number'])/'audio.wav')
        y*=10**((goal-t['lufs'])/20)
        dest=TARGET/(letter+'.wav')
        sf.write(dest,y,RATE,subtype='PCM_16')
        z=read(dest)
        assert abs(meter.integrated_loudness(z)-goal)<.05 and peak(z)<-1
    KEY.write_text(json.dumps(data,indent=2),encoding='utf8')
    print('6 distinct new takes, 3 per model, matched style, lyrics, seeds, gain only.',goal,'LUFS, below -1 dBTP')
if __name__=='__main__':prepare()
