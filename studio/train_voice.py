"""Isolated, local RVC v2 training on a frozen list of a singer's uploaded stems."""
import json
import os
from pathlib import Path
import random
import sys
import time

import numpy as np
import soundfile as sf
import soxr
from scipy.signal import butter, sosfiltfilt

ROOT = Path(__file__).resolve().parents[1]
RVC = ROOT / "runtime/rvc-train"
WEIGHTS = ROOT / "models/voice/official/lj1995/VoiceConversionWebUI"
STEPS = 320
MAX_SECONDS = 600
MIN_SECONDS = 8


def progress(folder, phase, **fields):
    """Publish best-effort UI status, independently of checkpoint and audio writes."""
    tmp = folder / "progress.tmp"
    payload = json.dumps(dict(phase=phase, total=STEPS, **fields), ensure_ascii=False)
    # Windows may refuse an atomic replace while the status endpoint reads the file.
    # A single writer owns this folder. Keep the last complete snapshot on failure.
    for delay in (0, .01, .03, .08, .16):
        if delay:
            time.sleep(delay)
        try:
            tmp.write_text(payload, "utf8")
            tmp.replace(folder / "progress.json")
            return
        except PermissionError as exc:
            error = exc
        except OSError as exc:
            error = exc
            break
    print(f"Skipped progress update ({phase}): {error}", file=sys.stderr, flush=True)


def inspect_audio(path):
    try:
        info = sf.info(path)
    except (ValueError, RuntimeError, OSError) as exc:
        raise ValueError("오디오를 읽을 수 없어요. WAV, FLAC 또는 MP3로 다시 담아 주세요.") from exc
    if not (8000 <= info.samplerate <= 192000 and 1 <= info.channels <= 2):
        raise ValueError("모노 또는 스테레오 보컬 파일을 사용해 주세요.")
    if info.duration < 1.5:
        raise ValueError("파일 하나에 최소 1.5초 이상의 보컬이 필요해요.")
    return info.duration


def extract(folder, assets, torch):
    from infer.rmvpe import RMVPE
    from transformers import HubertModel
    hubert = HubertModel.from_pretrained(str(WEIGHTS / "hubert_base"), local_files_only=True).cuda().eval()
    pitch = RMVPE(str(WEIGHTS / "rmvpe.pt"), False, "cuda:0")
    parts, starts, records = [], [], []
    offset = 0
    separate=json.loads((folder/"input.json").read_text("utf8")).get("separate",[])
    for i, asset in enumerate(assets):
        path = folder / (asset+".vocal.wav") if asset in separate else folder.parents[1] / "assets" / asset
        duration = inspect_audio(path)
        voiced = 0
        # Bounded chunks avoid quadratic HuBERT memory use on a long vocal.
        with sf.SoundFile(path) as stream:
            size = int(np.ceil(len(stream) / np.ceil(duration / 12)))
            for block in stream.blocks(blocksize=size, dtype="float32", always_2d=True):
                progress(folder, "features", file=i+1, files=len(assets))
                y = block.mean(1)
                if not np.isfinite(y).all():
                    raise ValueError("오디오에 잘못된 값이 있어요.")
                if len(y) < 1.4 * stream.samplerate or np.max(abs(y)) < .001:
                    continue
                y = sosfiltfilt(butter(5, 48, "highpass", fs=stream.samplerate, output="sos"), y)
                y = np.float32(.9*y / max(1e-6, np.max(abs(y))))
                x = soxr.resample(y, stream.samplerate, 16000)
                wav = torch.from_numpy(soxr.resample(y, stream.samplerate, 40000))
                f0 = pitch.infer_from_audio(x, thred=.03)
                n = min(len(wav)//400, len(f0))
                f = torch.tensor(f0[:n], dtype=torch.float32)
                candidates = np.arange(3,n-130)
                coverage = np.convolve((f.numpy()>0).astype(float), np.ones(128), "valid")
                valid = candidates[coverage[candidates]>=52]
                if not len(valid):
                    continue
                feats = hubert(torch.from_numpy(x[None]).cuda()).last_hidden_state[0].cpu()
                ph = feats.repeat_interleave(2,0)[:n]
                if len(ph)<n:
                    ph=torch.cat([ph,ph[-1:].expand(n-len(ph),-1)])
                p=(1+254*(torch.log1p(f/700)-np.log1p(50/700))/(np.log1p(1100/700)-np.log1p(50/700))).round().clip(1,255).long()
                parts.append((ph,p,f,wav[:n*400]))
                starts.extend(int(v)+offset for v in valid)
                offset += n
                voiced += int((f>0).sum())
        records.append(dict(asset=asset, voiced=voiced/100))
    (folder/"sources.json").write_text(json.dumps(records), "utf8")
    seconds = round(sum(r["voiced"] for r in records), 2)
    if seconds < 5 or len(starts)<3:
        raise ValueError("목소리의 음높이가 잡히는 구간이 부족해요. 소음과 반주가 적은 독창을 5초 이상 포함해 주세요.")
    return [torch.cat(c).cuda() for c in zip(*parts)], starts, seconds


def train(folder, assets):
    os.environ.update(RVC_CUDA_GRAPH="0", HF_HUB_OFFLINE="1", HF_HOME=str(ROOT/"runtime/chorus-hf"))
    sys.path.insert(0,str(RVC))
    os.chdir(RVC)
    import torch
    import torch.nn.functional as F
    from infer.module.models import SynthesizerTrnMs768NSFsid, MultiPeriodDiscriminatorV2
    from infer.module import commons
    from train.mel_processing import spectrogram_torch, spec_to_mel_torch
    from train.losses import kl_loss, feature_loss
    if not torch.cuda.is_available():
        raise ValueError("RVC 학습에 필요한 CUDA 장치를 찾지 못했어요.")
    random.seed(42)
    torch.manual_seed(42)
    torch.set_num_threads(4)
    torch.backends.cuda.matmul.allow_tf32=True
    torch.backends.cudnn.allow_tf32=True
    with torch.no_grad():
        (ph,p,f,w),starts,voiced=extract(folder,assets,torch)
    torch.cuda.empty_cache()
    progress(folder,"train",step=0,voiced=voiced)
    cfg=json.loads((RVC/"configs/v1/40k.json").read_text())["model"]
    g=SynthesizerTrnMs768NSFsid(1025,32,**cfg,sr=40000,is_half=False)
    d=MultiPeriodDiscriminatorV2()
    for mod,letter in [(g,"G"),(d,"D")]:
        # Only the installed base checkpoints are loaded. Uploads are decoded as audio.
        state=torch.load(WEIGHTS/f"pretrained_v2/f0{letter}40k.pth",map_location="cpu",weights_only=True)["model"]
        mod.load_state_dict(state,strict=True)
        mod.cuda().train()
    del state
    def spec(x):
        return spectrogram_torch(x,2048,40000,400,2048)
    def mel(x):
        return spec_to_mel_torch(x,2048,125,40000,0.,None)
    def opt(m):
        return torch.optim.AdamW(m.parameters(),lr=.0001,betas=(.8,.99),eps=1e-9,fused=True)
    og,od=opt(g),opt(d)
    spectra=spec(w[None])[0].T
    lengths=torch.full((3,),128,device="cuda",dtype=torch.long)
    spk=torch.zeros(3,device="cuda",dtype=torch.long)
    for step in range(1,STEPS+1):
        loc=random.sample(starts,3)
        def cut(x,r=1):
            return torch.stack([x[i*r:(i+128)*r] for i in loc])
        spec_in=cut(spectra).transpose(1,2)
        og.zero_grad(set_to_none=True)
        with torch.autocast("cuda",dtype=torch.bfloat16):
            y,ids,_,mask,(_,zp,mp,lp,_,lq)=g(cut(ph),lengths,cut(p),cut(f),spec_in,lengths,spk)
        y=y.float()
        real=commons.slice_segments(cut(w,400)[:,None],ids*400,12800)
        od.zero_grad(set_to_none=True)
        with torch.autocast("cuda",dtype=torch.bfloat16):
            dr,df,_,_=d(real,y.detach())
        ld=sum(((1-a.float())**2).mean()+(b.float()**2).mean() for a,b in zip(dr,df))
        ld.backward()
        od.step()
        d.requires_grad_(False)
        with torch.autocast("cuda",dtype=torch.bfloat16):
            _,df,fr,ff=d(real,y)
        rec=F.l1_loss(mel(spec(y[:,0])),commons.slice_segments(mel(spec_in),ids,32))
        loss=45*rec+kl_loss(zp,lq,mp,lp,mask)+feature_loss(fr,ff)+sum(((1-a.float())**2).mean() for a in df)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(g.parameters(),1000.,error_if_nonfinite=True)
        og.step()
        d.requires_grad_(True)
        if step==1 or step%5==0:
            progress(folder,"train",step=step,voiced=voiced)
            print(step,float(rec),float(ld),float(loss),flush=True)
    config=[1025,32,192,192,768,2,6,3,0,"1",[3,7,11],[[1,3,5]]*3,[10,10,2,2],512,[16,16,4,4],109,256,40000]
    ckpt=dict(weight={k:v.cpu().half() for k,v in g.state_dict().items() if not k.startswith("enc_q.")},
              config=config,sr="40k",f0=1,version="v2",info=folder.name)
    torch.save(ckpt,folder/"model.pth")
    torch.save(ph[::2].contiguous().cpu(),folder/"bank.pt")
    return voiced


def preview(folder):
    sys.path.insert(0,str(ROOT/"chorus"))
    from voice import Voice
    model=Voice(folder/"model.pth",folder/"bank.pt")
    # A fixed held-out phrase for comparing versions. Never used in gradient updates.
    example=ROOT/"outputs/voice-test/bloom/source.wav"
    if not example.exists():
        example=folder.parents[1]/"assets"/json.loads((folder/"sources.json").read_text())[0]["asset"]
    with sf.SoundFile(example) as stream:
        y=stream.read(stream.samplerate*10,dtype="float32",always_2d=True).mean(1)
        x=soxr.resample(y,stream.samplerate,16000)
    x=np.pad(x[:len(x)//160*160],16000,mode="reflect")
    with model.t.inference_mode():
        pitch=model.pitch.infer_from_audio(x,thred=.03)[:len(x)//160]
        audio=model.sing(model.features(x),pitch,False)[40000:-40000]
    sf.write(folder/"preview.wav",audio,40000)


if __name__=="__main__":
    folder=Path(sys.argv[1]).resolve()
    progress(folder,"starting")
    try:
        assets=json.loads((folder/"input.json").read_text("utf8"))["assets"]
        voiced=train(folder,assets)
        progress(folder,"preview",voiced=voiced,step=STEPS)
        import gc,torch
        gc.collect()
        torch.cuda.empty_cache()
        preview(folder)
    except ValueError as exc:
        progress(folder,"error",error=str(exc)[:200])
        raise
