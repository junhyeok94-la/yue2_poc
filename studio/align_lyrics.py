"""Offline token alignment. Unmatched lines get provisional, editable energy-based starts."""
from difflib import SequenceMatcher
import json
import os
from pathlib import Path
import re
import sys
import numpy as np
import soundfile as sf
import soxr

ROOT = Path(__file__).resolve().parents[1]


def chars(s):
    return re.sub("[^가-힣a-z0-9]","",s.lower())


def cuts(x):
    i=0
    while len(x)-i > 29*16000:
        a=i+18*16000
        b=min(i+27*16000,len(x)-5*16000)
        e=(x[a:b][:((b-a)//160)*160].reshape(-1,160)**2).mean(1)
        end=a+int(np.argmin(np.convolve(e,np.ones(26),'valid'))+13)*160
        yield i,end
        i=end
    yield i,len(x)


def transcribe(x):
    os.environ["HF_HOME"]=str(ROOT/"runtime/chorus-hf")
    os.environ["HF_HUB_OFFLINE"]="1"
    import torch
    from transformers import (WhisperForConditionalGeneration, WhisperTokenizerFast,
                              WhisperFeatureExtractor, GenerationConfig)
    torch.set_num_threads(5)
    path=ROOT/"models/voice/official/openai/whisper-small"
    config=ROOT/"outputs/singer-audit/whisper"
    tok=WhisperTokenizerFast.from_pretrained(config,local_files_only=True)
    feat=WhisperFeatureExtractor.from_pretrained(path,local_files_only=True)
    model=WhisperForConditionalGeneration.from_pretrained(path,local_files_only=True,
                                                          attn_implementation="eager").eval()
    model.generation_config=GenerationConfig.from_pretrained(config,local_files_only=True)
    model.generation_config.forced_decoder_ids=None
    words=""
    stamps=[]
    with torch.inference_mode():
        for start,end in cuts(x):
            y=x[start:end]
            inputs=feat([y/max(.001,np.max(abs(y)))],sampling_rate=16000,return_tensors="pt",
                        return_attention_mask=True)
            out=model.generate(inputs.input_features,attention_mask=inputs.attention_mask,
                language="ko",task="transcribe",do_sample=False,max_new_tokens=190,
                return_token_timestamps=True,num_frames=len(y)//160,return_dict_in_generate=True)
            tokens=out.sequences[0].tolist()
            transcript=""
            for j,t in enumerate(out.token_timestamps[0].tolist()):
                decoded=chars(tok.decode(tokens[:j+1],skip_special_tokens=True))
                if len(decoded)>len(transcript):
                    stamps.extend([start/16000+float(t)]*(len(decoded)-len(transcript)))
                    transcript=decoded
            words+=transcript
    return words,stamps


def align(rows, x, words="", stamps=()):
    duration=len(x)/16000
    energy=np.sqrt((x[:len(x)//160*160].reshape(-1,160)**2).mean(1))
    energy=np.convolve(energy,np.ones(9)/9,"same")
    level=max(.0001,np.percentile(energy,80))
    activity=np.cumsum(.01+np.clip(energy/level,0,1))
    # Whisper may timestamp a token at the previous sustained vowel. Look for a
    # genuine breath on either side when the immediate neighbourhood is voiced.
    quiet=energy<max(.0008,level*.045)
    edges=np.diff(np.r_[0,quiet.astype(int),0])
    breaths=[(a/100,b/100) for a,b in zip(np.flatnonzero(edges==1),np.flatnonzero(edges==-1))
             if b-a>=13]
    active=[r.copy() for r in rows if not r.get("skip")]
    texts=[chars(r["text"]) for r in active]
    matches={}
    for i,j,n in SequenceMatcher(None,"".join(texts),words,autojunk=False).get_matching_blocks():
        matches.update((i+k,stamps[j+k]) for k in range(n))
    manual={i:r["start"] for i,r in enumerate(active) if "start" in r}
    manual[len(active)]=duration
    anchors={-1:0,**manual}
    offset=0
    weights=np.cumsum([0]+[max(1,len(t)) for t in texts])
    for i,(row,t) in enumerate(zip(active,texts)):
        hits=[(k,matches[offset+k]) for k in range(len(t)) if offset+k in matches]
        offset+=len(t)
        row["method"]="예상"
        if i in manual:
            row["method"]="직접"
        elif len(hits)>=max(2,len(t)*.38) and hits[0][0]<=2:
            estimate=hits[0][1]-.17*hits[0][0]
            prev=max(k for k in anchors if k<i)
            nxt=min(k for k in manual if k>i)
            if (prev<0 or estimate>=anchors[prev]+.2*(i-prev)) and estimate<=manual[nxt]-.2*(nxt-i):
                anchors[i]=max(0,estimate)
                row["method"]="인식"
    last=-1.
    for i,row in enumerate(active):
        if i in manual:
            last=row["start"]
            continue
        a=max(k for k in anchors if k<i)
        b=min(k for k in anchors if k>i)
        left,right=anchors[a],anchors[b]
        if i in anchors:
            t=anchors[i]
        else:
            lo,hi=min(len(activity)-1,int(left*100)),min(len(activity)-1,int(right*100))
            fraction=(weights[i]-weights[max(0,a)])/(weights[b]-weights[max(0,a)])
            t=np.searchsorted(activity,activity[lo]+fraction*(activity[hi]-activity[lo]))/100
            if i==0:
                voiced=np.flatnonzero(energy[:hi]>max(.002,np.percentile(energy,95)*.14))
                if len(voiced):t=voiced[0]/100
        # Prefer a breath just before a matched onset. Never cross a manual edit.
        lo=max(0,last+.04)
        hi=right-.04*(b-i)
        if hi<lo-1e-7:
            raise ValueError("두 시점 사이에 배정할 줄이 너무 많아요. 시작 시간을 다시 확인해 주세요.")
        candidates=[]
        for gap,onset in breaths:
            boundary=onset-min(.14,(onset-gap)/2)
            distance=max(0,gap-t,t-onset)
            if lo<=boundary<=hi and distance<min(2.6,(right-left)*.29):
                candidates.append((distance-.32*min(1,onset-gap),boundary))
        if candidates:
            _,boundary=min(candidates)
            if abs(boundary-t)>1.2:
                row["method"]="예상"
            t=boundary
        idx=np.arange(max(0,int((t-.54)*100)),min(len(energy),int((t+.16)*100)))
        if len(idx):
            cost=energy[idx]+np.percentile(energy,80)*.28*abs(idx/100-t+.09)
            t=idx[np.argmin(cost)]/100
        last=row["start"]=round(float(np.clip(t,lo,hi)),4)
    return active


def run(folder):
    rows=json.loads((folder/"input.json").read_text("utf8"))["ensemble"]["lines"]
    data,rate=sf.read(folder/"vocals.wav",always_2d=True,dtype="float32")
    x=soxr.resample(data.mean(1),rate,16000)
    transcript=("",[])
    if any(not r.get("skip") and "start" not in r for r in rows):
        try:
            transcript=transcribe(x)
        except (ImportError,OSError,RuntimeError,ValueError,IndexError,TypeError) as exc:
            print("Using estimated boundaries",exc)
    result=align(rows,x,*transcript)
    (folder/"alignment.json").write_text(json.dumps(result,ensure_ascii=False),"utf8")


if __name__=="__main__":
    run(Path(sys.argv[1]))
