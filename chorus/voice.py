"""Local monophonic transcription and RVC guide rendering, in 10 ms frames."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly, find_peaks
from scipy.ndimage import median_filter, gaussian_filter1d

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT/'outputs/voice-test/casting/runs/20261226-145434-c9fd'
WEIGHTS = ROOT/'models/voice/official/lj1995/VoiceConversionWebUI'
os.environ['HF_HOME']=str(ROOT/'runtime/chorus-hf')
os.environ['HF_HUB_OFFLINE'] = '1'
os.environ['RVC_CUDA_GRAPH'] = '0'
sys.path.insert(0,str(ROOT/'runtime/rvc-train'))


def segment(f, energy):
    """Split voiced runs on sustained pitch changes or rearticulation."""
    m = 69 + 12*np.log2(np.maximum(1,f)/440)
    m = median_filter(m,5)
    live = (m>28) & (energy>energy.max()*.018)
    edges = np.flatnonzero(np.diff(np.r_[False,live,False])).reshape(-1,2)
    notes = []
    for start,end in edges:
        dips = find_peaks(-gaussian_filter1d(energy[start:end],2),
                          prominence=.09*energy.max(),distance=13)[0]+start
        a = start
        for b in range(start+9,end-7):
            if b-a<9:
                continue
            base = np.median(m[a:b])
            delta = m[b:b+8]-base
            if (np.abs(np.median(delta))>1.25 and abs(m[b]-base)>.85) or b in dips:
                notes.append([int(a),int(b),round(float(base))])
                a=b
        if end-a>=7:
            notes.append([int(a),int(end),round(float(np.median(m[a:end])))])
    if not notes:
        raise ValueError('음높이를 찾지 못했어요. 반주 없이 한 음씩 조금 더 길게 불러 주세요.')
    return notes


def pronunciation(text):
    codes = text
    with tempfile.TemporaryDirectory(dir=ROOT/'outputs') as tmp:
        d=Path(tmp)
        (d/'codes.txt').write_text('\n'.join(map(str,codes)),encoding='utf8')
        subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-File',
                        str(ROOT/'chorus/heami.ps1'),tmp],check=True,timeout=55,
                       creationflags=subprocess.CREATE_NO_WINDOW)
        parts=[]
        for code in range(len(codes)):
            x,s=sf.read(d/f'{code}.wav')
            x=resample_poly(x,16000,s)
            active=np.flatnonzero(abs(x)>abs(x).max()*.025)
            if not len(active):
                raise ValueError('한국어 발음을 만들지 못했습니다.')
            parts.append(x[max(0,active[0]-400):active[-1]+400])
        return parts


class Voice:
    def __init__(self, checkpoint=RUN/'rain-320.pth', bank=RUN/'rain-bank.pt'):
        import torch
        from infer.rmvpe import RMVPE
        from transformers import HubertModel
        from infer.module.models import SynthesizerTrnMs768NSFsid
        self.t=torch
        torch.set_num_threads(4)
        self.pitch=RMVPE(str(WEIGHTS/'rmvpe.pt'),False,'cuda:0')
        self.hubert=HubertModel.from_pretrained(str(WEIGHTS/'hubert_base')).cuda().eval()
        ck=torch.load(checkpoint,map_location='cpu',weights_only=True)
        self.net=SynthesizerTrnMs768NSFsid(*ck['config'],is_half=False)
        del self.net.enc_q
        self.net.load_state_dict(ck['weight'])
        self.net.cuda().eval()
        self.bank=torch.load(bank,map_location='cuda',weights_only=True)

    def features(self,x):
        t=self.t
        x=np.float32(.9*x/max(.001,abs(x).max()))
        a=self.hubert(t.from_numpy(x[None]).cuda()).last_hidden_state[0]
        return t.nn.functional.interpolate(a.T[None],size=len(x)//160,
                                            mode='linear',align_corners=False)[0].T

    def sing(self,h,f,lyrics):
        t=self.t
        f=t.tensor(f,dtype=t.float32,device='cuda')
        dist,idx=t.cdist(h,self.bank).topk(8,largest=False)
        w=(dist+1e-5).pow(-4)
        near=(self.bank[idx]*w[:,:,None]).sum(1)/w.sum(1,keepdim=True)
        h=h+(near-h)*(.08 if lyrics else t.where(f[:,None]>0,.42,.12))
        p=(1+254*(t.log1p(f/700)-np.log1p(50/700))/(np.log1p(1100/700)-np.log1p(50/700))).round().clip(1,255).long()
        t.manual_seed(42)
        y=self.net.infer(h[None],t.tensor([len(h)],device='cuda'),p[None],f[None],
                         t.zeros(1,dtype=t.long,device='cuda'))[0][0,0].cpu().numpy()
        if not np.isfinite(y).all() or abs(y).max()<.00001:
            raise ValueError('가창 변환에 실패했습니다.')
        return y*.90/abs(y).max()

    def render(self,x,text=''):
        with self.t.no_grad():
            n=len(x)//160
            x=x[:160*n]
            if abs(x).max()<.002:
                raise ValueError('녹음이 너무 작습니다.')
            x=np.float32(.9*x/abs(x).max())
            energy=np.sqrt((x.reshape(-1,160)**2).mean(1))
            x=np.pad(x,8000,mode='reflect')
            f=self.pitch.infer_from_audio(x,thred=.03)[:n+100]
            notes=segment(f[50:-50],energy)
            h=self.features(x)
            if text:
                chars=re.sub('[^가-힣]','',text)
                if not chars or len(chars)>100:
                    raise ValueError('한글 가사 1~100음절을 입력해주세요.')
                if len(chars)>len(notes)*3:
                    raise ValueError(f'{len(notes)}개 음에 가사가 너무 길어요. 가사를 줄이거나 길게 불러 주세요.')
                # Keep coarticulation within phrases, preserve gaps in the original.
                groups=[]
                for a,b,_ in notes:
                    if groups and a-groups[-1][1]<18:
                        groups[-1][1]=b
                    else:
                        groups.append([a,b])
                groups=[g for g in groups if g[1]-g[0]>=12]
                if not groups:
                    groups=[[notes[0][0],notes[-1][1]]]
                ends=np.cumsum([b-a for a,b in groups])
                if ends[-1]<len(chars)*8:
                    raise ValueError('발음할 시간이 부족합니다. 가사를 조금 줄여 주세요.')
                lines=[re.sub('[^가-힣 ]','',l).strip() for l in text.splitlines()]
                lines=[l for l in lines if l]
                # When written lines do not match breath groups, stretch one
                # continuous reading over voiced frames without duplicating words.
                spans=[np.arange(a,b)+50 for a,b in groups]
                if len(lines)!=len(groups):
                    spans=[np.concatenate(spans)]
                    lines=[' '.join(lines)]
                clips=pronunciation(lines)
                for clip,frames in zip(clips,spans):
                    z=self.features(np.pad(clip,4800))[30:-30]
                    h[frames]=self.t.nn.functional.interpolate(z.T[None],size=len(frames),
                                        mode='linear',align_corners=False)[0].T
            y=self.sing(h,f,bool(text))[20000:-20000]
            return notes,y

