"""Choose whole lines by phonetic similarity, then render the fixed ACE pitch track."""
from ace_lyrics import OUT,D,lyrics,tests
import json,torch
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly
from scipy.ndimage import gaussian_filter1d
from voice import Voice
from ace_measure import measure

@torch.no_grad()
def generate():
    model=Voice()
    baseline='ace'
    candidates=[baseline]+[k for k in tests if k!='detail']
    refs=[D/'chiaki.wav',D/'tiger.wav',OUT/'pronunciation.wav']
    def samples(path):
        x,h=sf.read(path,always_2d=True)
        x=resample_poly(x.mean(1),16000,h)
        return np.float32(np.pad(x*.9/max(abs(x)),8000,mode='reflect'))
    target=samples(D/'ace/vocals.wav')
    n=len(target)//160
    pitch=model.pitch.infer_from_audio(target,thred=.03)[:n]
    def emb(x):
        return model.features(np.pad(x[:160*n],(0,max(0,n*160-len(x)))))
    def normalized(z):
        return torch.nn.functional.normalize(z-z.mean(dim=0),dim=1)
    vectors=[normalized(emb(samples(path))) for path in refs]
    features={k:emb(target if k==baseline else samples(OUT/(k+'.wav'))) for k in candidates}
    align=json.loads((D/'alignment.json').read_text('utf8'))
    i=0
    composite=features[baseline].clone()
    selected=[]
    for line in lyrics.splitlines():
        j=i+len(line.replace(' ',''))
        a,b=align[i][1]+50,align[j-1][2]+50
        indices=torch.arange(a,b,device='cuda')
        mask=(indices[:,None]-indices[None,:]).abs()>14
        def score(h):
            x=normalized(h)[a:b]
            def compare(v):
                sim=(x@v[a:b].T).masked_fill(mask,-1)
                per_frame=sim.max(0).values
                # Equal weight per lyric syllable, so long vowels cannot
                # outweigh a dropped short syllable. Reward weak spots too.
                units=torch.stack([per_frame[l+50-a:r+50-a].mean() for _,l,r in align[i:j]])
                return (.6*units.mean()+.4*units.min()).item()
            return np.mean([compare(v) for v in vectors])
        scores={k:score(h) for k,h in features.items()}
        best=max(scores,key=scores.get)
        # Prefer the user's selected take when the phonetic difference is small.
        if scores[best] - scores[baseline] < .05:
            best=baseline
        print(line,sorted(scores,key=scores.get,reverse=True)[:4])
        selected.append(dict(line=line,choice=best,scores=scores))
        lo=0 if i==0 else (align[i-1][2]+align[i][1])//2+50
        hi=n if j==len(align) else (align[j-1][2]+align[j][1])//2+50
        composite[lo:hi]=features[best][lo:hi]
        i=j
    (OUT/'comp.json').write_text(json.dumps(selected,ensure_ascii=False,indent=2),'utf8')
    y=model.sing(composite,pitch,True)[20000:-20000]
    sf.write(OUT/'comp.wav',y,40000)
    v=model.pitch.infer_from_audio(samples(OUT/'comp.wav'),thred=.03)[:n]
    report=measure(pitch[50:-50],v[50:-50])
    (OUT/'comp-pitch.json').write_text(json.dumps(report))
    print(report)
if __name__=='__main__':generate()
