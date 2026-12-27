"""Re-voice this 11.4 s performance, without replacing the B/C baseline."""
from pathlib import Path
import base64, io, json, re, sys
from urllib.request import Request, urlopen

import numpy as np
import soundfile as sf
from scipy.ndimage import gaussian_filter1d, median_filter
from scipy.signal import resample_poly

sys.path.insert(0,'runtime/ds-lib')
import onnxruntime as ort

folder=Path('outputs/chorus-compare')
base=Path('models/tiger')
raw,sr=sf.read(folder/'raw.wav')
pitch=np.load(folder/'pitch.npy')
assert sr==16000 and len(raw)==182400 and len(pitch)==1140

# Boundaries (centiseconds) chosen by ear and amplitude/spectral transitions.
# Each entry is pronunciation, onset, end, consonant lengths (ms) in order.
score=[
 [('나',85,107,[58]), ('는',112,135,[47,48]), ('괜',135,163,[69,34,46]),
  ('차',163,190,[86]), ('나',190,365,[76])],
 [('이',393,409,[]), ('제',409,470,[107]), ('는',470,563,[54,76])],
 [('너',621,645,[58]), ('업',645,699,[56]), ('씨',699,752,[116]), ('도',752,824,[65]),
  ('잘',824,878,[95,54]), ('지',878,931,[93]), ('내',931,1008,[58])],
 [('정',1040,1089,[94,54]), ('말',1089,1140,[46,56])]]
phones=(base/'dsacoustic/phonemes.txt').read_text().splitlines()
mapping=dict(re.findall(r'grapheme: ([가-힣])\s+phonemes: \[([^\]]+)\]',(base/'dsdur/dsdict.yaml').read_text('utf8')))
fps=44100/512
def frame(cs):
    return round(cs*fps/100)

def controls():
    ids,durations=[],[]
    def append(phone,frames):
        assert frames>0
        ids.append(phones.index(phone))
        durations.append(frames)
    tempo=np.ones(frame(len(pitch)),dtype=np.float32)
    for phrase in score:
        for syll,a,b,ms in phrase:
            gap=frame(a)-sum(durations)
            if gap:
                append('SP',gap)
            symbols=mapping[syll].split(', ')
            cons=iter(ms)
            lens=[0 if p in 'a oo ee eo ux iy'.split() else round(next(cons)*fps/1000) for p in symbols]
            lens[lens.index(0)]=frame(b)-frame(a)-sum(lens)
            for p,d in zip(symbols,lens):
                append(p,d)
            tempo[frame(a):frame(b)]=np.interp(b-a,[18,35,100],[1.06,1.01,.94])
    assert sum(durations)==len(tempo)
    # Keep continuous pitch slides even when a single vowel spans multiple notes.
    live=np.flatnonzero(pitch>0)
    axis=np.arange(len(tempo))*100/fps
    logf=np.interp(axis,live,np.log2(pitch[live]))
    smooth=median_filter(logf,3)
    logf=np.where(abs(logf-smooth)>.12,smooth,logf)
    f0=(2**gaussian_filter1d(logf,.82))[None].astype('float32')
    emb=np.fromfile(base/'dsacoustic/tiger_fresh.emb',dtype='float32')
    return dict(tokens=np.array([ids],np.int64),durations=np.array([durations],np.int64),
                f0=f0,gender=np.zeros_like(f0),velocity=gaussian_filter1d(tempo,2)[None],
                spk_embed=np.tile(emb,(1,len(tempo),1)),depth=np.array(.55,np.float32),
                steps=np.array(32,np.int64))

def synthesize():
    opt=ort.SessionOptions()
    opt.intra_op_num_threads=4
    opt.graph_optimization_level=ort.GraphOptimizationLevel.ORT_DISABLE_ALL
    ort.set_seed(42)
    def run(path,args):
        model=ort.InferenceSession(str(base/path),opt,providers=['CPUExecutionProvider'])
        return model.run(None,args)[0]
    args=controls()
    mel=run('dsacoustic/acoustic.onnx',args)
    return run('dsvocoder/tgm_hifigan.onnx',dict(mel=mel,f0=args['f0'])).flatten()[:1140*441]

def envelope(x,rate):
    power=(x[:1140*(rate//100)].reshape(1140,-1)**2).mean(1)
    rms=np.sqrt(gaussian_filter1d(power,4))
    return rms/np.percentile(rms,92)

def shape(y,rate,amount):
    # TIGER has no explicit energy control. Transfer broad dynamics after rendering.
    ref=envelope(raw,sr)
    env=envelope(y,rate)
    gain=np.clip(((.04+ref)/(.04+env))**amount,.29,1.8)
    gain=gaussian_filter1d(gain,2)
    x=y*np.interp(np.arange(len(y))*100/rate,np.arange(len(gain))+.5,gain)
    x[-rate//100:]*=np.linspace(1,0,rate//100)
    assert np.isfinite(x).all() and abs(x).max()>1e-5
    return .91*x/abs(x).max()

if __name__=='__main__':
    e=shape(synthesize(),44100,.76)
    sf.write(folder/'e.wav',e,44100)
    buf=io.BytesIO()
    sf.write(buf,resample_poly(e,160,441),16000,format='WAV')
    req=Request('http://127.0.0.1:7881/audio',json.dumps({'wav':base64.b64encode(buf.getvalue()).decode()}).encode(),{'Content-Type':'application/json'})
    with urlopen(req,timeout=120) as res:
        f,hz=sf.read(io.BytesIO(base64.b64decode(json.load(res)['wav'])))
    sf.write(folder/'f.wav',shape(f,hz,.63),hz)

