"""Compare voicing and pitch on the same clock (no time warp or manual note edits)."""
import json
import numpy as np
from scipy.signal import resample_poly
import soundfile as sf
from ace_lyrics import D,OUT
from voice import WEIGHTS
from infer.rmvpe import RMVPE

def measure(reference,test):
    # 10-ms frames. Only score regions the director actually sang.
    ref=reference>0
    overlap=ref & (test>0)
    delta=np.abs(12*np.log2(test[overlap]/reference[overlap]))
    return dict(within_one=round(100*float((delta<=1).sum())/ref.sum(),1),
                median_error=round(float(np.median(delta)),2),
                voiced_iou=round(100*float(overlap.sum())/(ref|(test>0)).sum(),1))

if __name__=='__main__':
    pitch=RMVPE(str(WEIGHTS/'rmvpe.pt'),False,'cuda:0')
    def detect(path):
        x,h=sf.read(path,always_2d=True)
        x=resample_poly(x.mean(1),16000,h)
        x=np.pad(np.float32(.9*x/max(abs(x))),8000,mode='reflect')
        return pitch.infer_from_audio(x,thred=.03)[50:50+len(ref)]
    ref=np.load(D/'f0.npy')
    baseline=detect(D/'ace.wav')
    results={}
    for path in [D/'ace.wav',*sorted(OUT.glob('*.wav'))]:
        if path.stem in ('raw','pronunciation') or '-' in path.stem:continue
        f=detect(path)
        results[path.stem]={'hum':measure(ref,f),'baseline':measure(baseline,f)}
        print(path.stem,results[path.stem])
    (OUT/'metrics.json').write_text(json.dumps(results,indent=2))

