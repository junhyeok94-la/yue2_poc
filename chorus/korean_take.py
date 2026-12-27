"""Automated Korean SVS with CODEJIN DiffSingerKR (Space 26f95ac), then optional RVC."""
from studio_audition import out, score, source, lyrics
from pathlib import Path
import sys, yaml, torch
import numpy as np
from scipy.signal import resample_poly
from scipy.ndimage import gaussian_filter1d
import soundfile as sf
from types import SimpleNamespace

root = Path('runtime/diffsinger-kr')
sys.path.insert(0,str(root))
from Modules.Modules import DiffSinger

def config(path):
    return yaml.safe_load((root/path).read_text('utf8'))

def ns(x):
    return SimpleNamespace(**{k:ns(v) for k,v in x.items()}) if isinstance(x,dict) else x

def decompose(ch):
    k = ord(ch)-44032
    return ('ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ'[k//588],chr(0x314f+k//28%21),
            ' ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ'[k%28].strip()+'_')

@torch.inference_mode()
def korean(events):
    torch.manual_seed(42)
    hp = ns(config('Hyper_Parameters.yaml'))
    model = DiffSinger(hp)
    state = torch.load(root/'Checkpoint/S_200000.pt',map_location='cpu',weights_only=True)
    model.load_state_dict(state['Model']['DiffSVS'])
    del state
    model.eval().cuda()
    vocoder = torch.jit.load(str(root/'vocoder.pts'),map_location='cpu').cuda().eval()
    ids = config(hp.Token_Path)
    limits = config(hp.Mel_Range_Info_Path)['CSD']
    hz = hp.Sound.Sample_Rate
    frame = lambda t: round(t*hz/100/hp.Sound.Frame_Shift)
    tensor = lambda z:torch.tensor(z,dtype=torch.long,device='cuda')
    spoken=[e[0] for e in events]
    takes = [('korean',spoken,3),('written',''.join(lyrics.split()),3)]
    if 'diction' in sys.argv:
        takes = [('clear',spoken,5),('soft',spoken,4)]
    for name,chars,consonant in takes:
        tokens,notes,durations = [],[],[]
        def emit(phone,n,key):
            tokens.extend([ids[phone]]*n)
            notes.extend([key]*n)
            durations.extend(range(n))
        for c,(_,a,b,m) in zip(chars,events):
            emit('<X>',frame(a)-len(tokens),0)
            d = frame(b)-frame(a)
            edge = min(d//3,consonant)
            for phone,n in zip(decompose(c),(edge,d-2*edge,edge)):
                emit(phone,n,min(89,max(65,m+12)))
        emit('<X>',frame(40),0)
        _,mel,_,_ = model(tensor([tokens]),tensor([notes]),tensor([durations]),
                         tensor([len(tokens)]),tensor([0]),tensor([0]))
        mel = (mel.clamp(-1,1)+1)*.5*(limits['Max']-limits['Min'])+limits['Min']
        y = vocoder(mel).float().flatten().cpu().numpy()[:round(events[-1][2]*hz/100)]
        if 'diction' in sys.argv:
            y[:round((events[0][1]/100-.2)*hz)]=0
            y[:round(events[0][1]/100*hz)] *= np.linspace(0,1,round(events[0][1]/100*hz))**6
            y[-hz//20:] *= np.linspace(1,0,len(y[-hz//20:]))
        assert np.isfinite(y).all() and max(abs(y))>.001
        sf.write(out/(name+'.wav'),.91*y/max(abs(y)),hz)
        print(name, len(y)/hz)

@torch.no_grad()
def convert(events,pitch,f):
    from voice import Voice
    voice=Voice()
    raw,_=sf.read(source)
    takes=[('korean','singer'),('written','singer2')]
    if 'diction' in sys.argv:
        takes=[('clear','clear-rvc'),('soft','soft-rvc')]
    for src,name in takes:
        x,r=sf.read(out/(src+'.wav'))
        x=resample_poly(x,16000,r)[:len(f)*160]
        guide=np.pad(x.astype('float32'),8000)
        h=voice.features(guide)
        measured=voice.pitch.infer_from_audio(guide,thred=.03)[50:50+len(f)]
        mask=np.zeros(len(f),bool)
        for _,a,b,_ in events:
            mask[a:b]=True
        p=440*2**((pitch-69)/12)
        contour=np.where(mask & (measured>0),p,0)
        y=voice.sing(h,np.pad(contour,50),True)[20000:-20000]
        rms=np.mean(raw[:len(f)*160].reshape(-1,160)**2,axis=1)**.5
        env=gaussian_filter1d(rms,8)
        gain=.50+.6*(env/env.max())**.55
        y*=np.interp(np.arange(len(y))/400,np.arange(len(f)),gain)
        if 'diction' in sys.argv:
            y[-2000:] *= np.linspace(1,0,2000)
        sf.write(out/(name+'.wav'),.92*y/max(abs(y)),40000)
        print(name,len(y)/40000)

@torch.no_grad()
def transfer(names):
    """Retain Korean articulations, align to the generative take on the same clock."""
    from voice import Voice
    from scipy.spatial.distance import cdist
    voice=Voice()
    def read(key):
        y,h=sf.read(out/(key+'.wav'),always_2d=True)
        x=resample_poly(y.mean(1),16000,h)[:len(f)*160]
        x=np.pad(np.float32(.9*x/max(abs(x))),8000)
        z=voice.features(x)
        p=voice.pitch.infer_from_audio(x,thred=.03)[:len(z)]
        return x,z,p
    events,_,f=score()
    _,ref,rf=read('clear')
    a=np.arange(len(ref))
    def norm(z):
        return torch.nn.functional.normalize(z-z.mean(0),dim=1).cpu().numpy()
    for key in names:
        x,h,p=read(key)
        cost=cdist(norm(h),norm(ref),'cosine')+.14*((a[:,None]-a[None,:])/12)**2
        cost+=.3*((p[:,None]>0)!=(rf[None,:]>0))
        D=np.full((len(h)+1,len(h)+1),np.inf)
        D[0,0]=0.
        for i in a:
            for j in range(max(0,i-18),min(len(h),i+19)):
                D[i+1,j+1]=cost[i,j]+min(D[i,j],D[i+1,j]+.09,D[i,j+1]+.09)
        i=j=len(h)
        path=[]
        while i*j:
            path.append((i-1,j-1))
            di,dj=((1,1),(0,1),(1,0))[np.argmin((D[i-1,j-1],D[i,j-1],D[i-1,j]))]
            i-=di
            j-=dj
        u,v=np.array(path).T
        z=np.bincount(u,weights=v)/np.bincount(u)
        pos=np.clip(gaussian_filter1d(z,1.2),0,len(h)-1)
        alpha=torch.as_tensor((pos%1)[:,None],device=h.device,dtype=h.dtype)
        pred=ref[pos.astype(int)]*(1-alpha)+ref[np.ceil(pos).astype(int)]*alpha
        # Favor the score for divergent articulations and the generated performance elsewhere.
        reliability=(norm(h)*norm(pred)).sum(1)
        use=np.zeros(len(h))
        for _,start,end,_ in events:
            sl=slice(start+50,end+50)
            use[sl]=np.clip(1.7-2*reliability[sl],.15,.98)
        blend=gaussian_filter1d(use,2)
        mix=h+(pred-h)*torch.as_tensor(blend[:,None],device=h.device,dtype=h.dtype)
        y=voice.sing(mix,p,True)[20000:-20000]
        y[-1600:]*=np.linspace(1,0,1600)
        sf.write(out/(key+'-aligned.wav'),y,40000)
        # Alternative using only the guide lyrics and the singing take's intonation.
        voiced=np.flatnonzero(p>0)
        melody=np.exp(np.interp(a,voiced,np.log(p[voiced])))
        voiced_mask=(rf>0) & (use>0)
        performance=voice.sing(ref,np.where(voiced_mask,melody,0),True)[20000:-20000]
        intensity=np.mean(x[:160*len(h)].reshape(-1,160)**2,axis=1)**.5
        envelope=gaussian_filter1d(intensity,6)[50:-50]
        gain=.4+.6*(envelope/max(envelope))**.55
        performance*=np.interp(np.arange(len(performance))/400,np.arange(len(gain)),gain)
        performance[-2400:]*=np.linspace(1,0,2400)
        sf.write(out/(key+'-melody.wav'),.9*performance/max(abs(performance)),40000)
        print(key,len(y)/40000)

@torch.no_grad()
def cast(names):
    from voice import Voice
    voice=Voice()
    for name in names:
        x,h=sf.read(out/(name+'.wav'),always_2d=True)
        x=resample_poly(x.mean(axis=1),16000,h).astype('float32')
        _,y=voice.render(x)
        sf.write(out/(name+'-seoyun.wav'),y,40000)
        print(name,len(y)/40000)

if __name__=='__main__':
    torch.set_num_threads(4)
    if sys.argv[1:2]==['cast']:
        cast(sys.argv[2:])
        sys.exit()
    if sys.argv[1:2]==['transfer']:
        transfer(sys.argv[2:])
        sys.exit()
    events,pitch,f=score()
    if 'synth' in sys.argv: korean(events)
    if 'convert' in sys.argv: convert(events,pitch,f)
