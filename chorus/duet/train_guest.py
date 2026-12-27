"""Train an isolated guest model on the user's YuE2 track 그리워해."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path.cwd()/'outputs/voice-test'))
from rvc_data import *
import random
home=lab/'casting'
out=lab/'duet'
out.mkdir(exist_ok=True)
track='233236-d43cca48'
clips={c['id']:c for c in json.loads((home/track/'clips.json').read_text('utf8')) if c['ratio']>=.75 and c['end']<=11232}
items={i:(0,c['end']-c['start']) for i,c in clips.items()}
def store(p,data):p.write_text(json.dumps(data,indent=2),encoding='utf8')
random.seed(42)
data={}
@torch.no_grad()
def training_features():
    from infer.rmvpe import RMVPE
    from transformers import HubertModel
    hubert=HubertModel.from_pretrained(str(weights/'hubert_base')).cuda().eval()
    pitch=RMVPE(str(weights/'rmvpe.pt'),False,'cuda:0')
    pieces=[]
    records_used=[]
    for ident,(a,b) in items.items():
        c=clips[ident]
        y,h=sf.read(home/c['track']/(ident+'.wav'))
        assert h==44100
        y=y[441*a:441*b]
        assert len(y)==441*(b-a)
        if np.max(abs(y))<.001:raise ValueError('Silent selection '+ident)
        y=sosfiltfilt(butter(5,48,'highpass',fs=h,output='sos'),y)
        y=.9*y/max(abs(y))
        x=resample_poly(y,160,441).astype('float32')
        f=pitch.infer_from_audio(x,thred=.03)
        feats=hubert(torch.from_numpy(x[None]).cuda()).last_hidden_state[0].cpu()
        w=torch.tensor(resample_poly(y,400,441),dtype=torch.float32)
        n=min(len(w)//400,len(f))
        f=torch.tensor(f[:n],dtype=torch.float32)
        p=(1+254*(torch.log1p(f/700)-np.log1p(50/700))/(np.log1p(1100/700)-np.log1p(50/700))).round().clip(1,255).long()
        ph=feats.repeat_interleave(2,0)[:n]
        if len(ph)<n:ph=torch.cat([ph,ph[-1:].expand(n-len(ph),-1)])
        pieces.append((ph,p,f,w[:n*400]))
        records_used.append({'clip':ident,'start':(c['start']+a)/100,'end':(c['start']+b)/100,'voiced':int((f>0).sum())/100})
    store(out/'sources.json',records_used)
    return pieces
pieces=training_features()
starts=[]
boundary=0
for part in pieces:
    n=len(part[2])
    candidates=np.arange(3,n-130)
    coverage=np.convolve((part[2].numpy()>0).astype(float),np.ones(128),'valid')
    valid=candidates[coverage[candidates]>=52]
    if not len(valid):valid=[int(candidates[np.argmax(coverage[candidates])])]
    starts.extend([int(v)+boundary for v in valid])
    boundary+=n
data['guest']=tuple(torch.cat(cols) for cols in zip(*pieces))
torch.save(data,out/'features.pt')
data={k:tuple(t.cuda() for t in col) for k,col in data.items()}
torch.cuda.empty_cache()
print('training clips',len(pieces),'frames',boundary,flush=True)

g=SynthesizerTrnMs768NSFsid(1025,32,**config,sr=40000,is_half=False)
d=MultiPeriodDiscriminatorV2()
for mod,letter in [(g,'G'),(d,'D')]:
    state=torch.load(weights/('pretrained_v2/f0'+letter+'40k.pth'),map_location='cpu',weights_only=False)['model']
    print(letter,mod.load_state_dict(state,strict=True))
    mod.cuda().train()
del state
ph,p,f,w=data['guest']
s=spec(w[None])[0]
bank=ph[::2].contiguous()
torch.save(bank.cpu(),out/'guest-bank.pt')
bs=3
lengths=torch.full((bs,),128,device='cuda',dtype=torch.long)
spk=torch.zeros(bs,device='cuda',dtype=torch.long)
def opt(m):return torch.optim.AdamW(m.parameters(),lr=0.0001,betas=(.8,.99),eps=1e-9,fused=True)
og,od=opt(g),opt(d)
now=time.time()
for step in range(1,321):
    loc=random.sample(starts,bs)
    def cut(x,r=1):return torch.stack([x[i*r:(i+128)*r] for i in loc])
    spec_in=cut(s.T).transpose(1,2)
    og.zero_grad(set_to_none=True)
    with torch.autocast('cuda',dtype=torch.bfloat16):
        y,ids,_,mask,(z,zp,mp,lp,mq,lq)=g(cut(ph),lengths,cut(p),cut(f),spec_in,lengths,spk)
    y=y.float()
    real=commons.slice_segments(cut(w,400)[:,None],ids*400,12800)
    od.zero_grad(set_to_none=True)
    with torch.autocast('cuda',dtype=torch.bfloat16):
        dr,df,_,_=d(real,y.detach())
    ld=sum(((1-a.float())**2).mean()+(b.float()**2).mean() for a,b in zip(dr,df))
    ld.backward()
    od.step()
    d.requires_grad_(False)
    with torch.autocast('cuda',dtype=torch.bfloat16):
        _,df,fr,ff=d(real,y)
    rec=F.l1_loss(mel(spec(y[:,0])),commons.slice_segments(mel(spec_in),ids,32))
    loss=45*rec+kl_loss(zp,lq,mp,lp,mask)+feature_loss(fr,ff)+sum(((1-a.float())**2).mean() for a in df)
    loss.backward()
    torch.nn.utils.clip_grad_norm_(g.parameters(),1000.,error_if_nonfinite=True)
    og.step()
    d.requires_grad_(True)
    if step in [1,5] or step%10==0:print(step,round(time.time()-now,1),float(rec),float(ld),float(loss),flush=True)
    if step==320:
        ckpt={'weight':{k:v.cpu().half() for k,v in g.state_dict().items() if not k.startswith('enc_q.')},'config':[1025,32,192,192,768,2,6,3,0,'1',[3,7,11],[[1,3,5]]*3,[10,10,2,2],512,[16,16,4,4],109,256,40000],'sr':'40k','f0':1,'version':'v2','info':'guest '+str(step)}
        torch.save(ckpt,out/f'guest-{step}.pth')
