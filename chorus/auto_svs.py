"""Score-free alignment from RMVPE, onsets, Korean lyric lines and DS duration model."""
import re, sys, json
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy.ndimage import gaussian_filter1d,median_filter
from auto_compare import D, source, lyrics
sys.path.insert(0,'runtime/ds-lib')
import onnxruntime as ort

fps=44100/512
base=Path('models/chiaki/Chiaki')
tiger=Path('models/tiger')
opt=ort.SessionOptions()
opt.intra_op_num_threads=4
opt.graph_optimization_level=ort.GraphOptimizationLevel.ORT_DISABLE_ALL
ort.set_seed(42)
def run(p,**args):
    return ort.InferenceSession(str(p),opt,providers=['CPUExecutionProvider']).run(None,args)
def read(p):
    return json.loads(p.read_text('utf8'))
def vector(xs):
    return np.asarray([xs],np.int64)
def reading(line):
    # Korean coda liaison before an initial null consonant, including ㄶ and ㅄ.
    out=[]
    for c in re.findall('[가-힣]',line):
        x=ord(c)-44032
        if out and x//588==11:
            final=out[-1]%28
            if final in (6,18):
                keep,attack={6:(4,11),18:(17,10)}[final]
                out[-1]+=keep-final
                x+=(attack-11)*588
        out.append(x)
    return ''.join(chr(x+44032) for x in out)

def align(f,x,lines):
    # Partition at the longest internal silences, without reading any old timings.
    voiced=np.flatnonzero(f>0)
    cuts=np.argsort(-np.diff(voiced))[:len(lines)-1]+1
    phrases=np.split(voiced,np.sort(cuts))
    energy=np.sqrt((x.reshape(-1,160)**2).mean(1))
    logamp=np.log(energy+.0001)
    level=gaussian_filter1d(logamp,2)
    novelty=np.maximum(0,np.gradient(level))*4
    spec=np.log1p(80*abs(np.fft.rfft(x.reshape(-1,160),axis=1)))
    flux=gaussian_filter1d(np.maximum(0,np.diff(spec,axis=0,prepend=spec[:1])).mean(1),1.3)
    onset=novelty+flux/max(.01,np.percentile(flux,95))
    score=[]
    for phrase,line in zip(phrases,lines):
        start,end=int(phrase[0]),int(phrase[-1])+1
        k=len(line)
        # Dynamic programming favors spectral changes and note attacks over equal divisions.
        prev={start:(0,[start])}
        avg=(end-start)/k
        for i in range(1,k):
            step={}
            for b in range(start+12*i,end-12*(k-i)+1):
                candidates=[(cost+((b-a)/avg-1)**2,seq) for a,(cost,seq) in prev.items() if b-a>=12]
                if not candidates: continue
                cost,seq=min(candidates)
                step[b]=(cost-1.3*onset[b],seq+[b])
            prev=step
        _,seq=min((cost+.3*((end-a)/avg-1)**2,s) for a,(cost,s) in prev.items())
        bounds=seq+[end]
        score.extend(zip(line,bounds,bounds[1:]))
    return score

def synth():
    f=np.load(D/'f0.npy')
    raw,sr=sf.read(source)
    assert sr==16000
    raw=raw[:len(f)*160]
    score=align(f,raw,[reading(line) for line in lyrics.splitlines() if line.strip()])
    print(score,flush=True)
    (D/'alignment.json').write_text(json.dumps(score,ensure_ascii=False),encoding='utf8')
    frame=lambda c:round(c*fps/100)
    N=frame(len(f))
    v=np.flatnonzero(f>0)
    pitch=gaussian_filter1d(np.interp(np.arange(N)*100/fps,v,np.log2(f[v])),1)
    f0=(2**pitch)[None].astype('float32')
    midi=(69+12*(pitch-np.log2(440)))[None].astype('float32')
    def dictionary(p):
        return {c:ph.split(', ') for c,ph in re.findall(r'grapheme: ([가-힣]),?\s+phonemes: \[([^\]]+)\]',p.read_text('utf8'))}
    ko=dictionary(base/'dsdur/dsdict-ko.yaml')
    tg=dictionary(tiger/'dsdur/dsdict.yaml')
    words=[]
    end=0
    for c,a,b in score:
        if frame(a)>end: words.append(('SP',frame(a)-end))
        words.append((c,frame(b)-frame(a)))
        end=frame(b)
    if N>end: words.append(('SP',N-end))
    def parts(bank,c):
        return ['SP'] if c=='SP' else bank[c]
    symbols=[s for c,_ in words for s in parts(ko,c)]
    lang=vector([8 if p.startswith('ko/') else 0 for p in symbols])
    def tokens(name):
        ids=read(base/'files'/name)
        return vector([ids[p] for p in symbols])
    vp=tokens('phonemes-variance.json')
    div=[len(parts(ko,c)) for c,d in words]
    dur=[d for c,d in words]
    center=np.cumsum(dur)-np.array(dur)//2-1
    phm=np.repeat(midi[0,center].round().astype('int64'),div)
    def embed(kind,n):
        return np.tile(np.fromfile(base/kind/'embeds/chiaki.emb',np.float32),(1,n,1))
    enc,mask=run(base/'files/linguistic-dur.onnx',tokens=vp,languages=lang,word_div=vector(div),word_dur=vector(dur))
    pred=run(base/'files/dur.onnx',encoder_out=enc,x_masks=mask,ph_midi=phm[None],spk_embed=embed('dsdur',len(symbols)))[0].flatten()
    durations=[]
    for group,total in zip(np.split(pred,np.cumsum(div)[:-1]),dur):
        weights=np.maximum(group,.01)
        bounds=np.rint(np.cumsum(weights)/weights.sum()*(total-len(group))).astype(int)
        durations.extend(1+np.diff(np.r_[0,bounds]))
    pd=vector(durations)
    assert pd.sum()==N and pd.min()>0
    enc,_=run(base/'files/linguistic-variance.onnx',tokens=vp,languages=lang,ph_dur=pd)
    z=np.zeros_like(f0)
    breath,tension=run(base/'files/variance.onnx',encoder_out=enc,ph_dur=pd,pitch=midi,breathiness=z,tension=z,retake=np.ones((1,N,2),bool),spk_embed=embed('dsvariance',N),steps=np.array(40,np.int64))
    def render(name,model,vocoder,**args):
        mel=run(model,f0=f0,gender=z,velocity=np.ones_like(z),steps=np.array(20,np.int64),**args)[0]
        y=run(vocoder,mel=mel,f0=f0)[0].flatten()
        assert np.isfinite(y).all() and abs(y).max()>.0001
        # Same broad dynamic transfer for both voicebanks.
        def env(x,rate):
            e=np.sqrt(gaussian_filter1d(np.mean(x[:len(x)//rate*rate].reshape(-1,rate)**2,1),4))
            return e/max(1e-6,np.percentile(e,92))
        e=env(y,441)
        gain=np.clip(((.04+env(raw,160)[:len(e)])/(e+.04))**.68,.3,1.7)
        y=y*np.interp(np.arange(len(y))/441,np.arange(len(e)),gain)
        sf.write(D/(name+'.wav'),.92*y/abs(y).max(),44100)
        print(name,'done',flush=True)
    render('chiaki',base/'files/acoustic.onnx',next((base/'dsvocoder').glob('*.onnx')),tokens=tokens('phonemes.json'),languages=lang,durations=pd,depth=np.array(.3,np.float32),tension=tension,breathiness=breath,spk_embed=embed('',N))
    phones=(tiger/'dsacoustic/phonemes.txt').read_text().splitlines()
    ts=[s for c,d in words for s in parts(tg,c)]
    assert div==[len(parts(tg,c)) for c,d in words]
    render('tiger',tiger/'dsacoustic/acoustic.onnx',tiger/'dsvocoder/tgm_hifigan.onnx',tokens=vector([phones.index(s) for s in ts]),durations=pd,depth=np.array(.55,np.float32),spk_embed=np.tile(np.fromfile(tiger/'dsacoustic/tiger_fresh.emb',np.float32),(1,N,1)))
if __name__=='__main__':synth()
