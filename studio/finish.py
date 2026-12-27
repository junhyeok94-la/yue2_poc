"""Non-destructive trims and short auditions. Never rewrite a source take."""
from io import BytesIO
import json
import math
from pathlib import Path
import tempfile
import time

import numpy as np
import soundfile as sf
import soxr

import engine
from store import ID, Conflict, pack, require, uid


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def window(spec, seconds):
    require(isinstance(spec, dict))
    start, end = spec.get("start", 0), spec.get("end", seconds)
    fade_in, fade_out = spec.get("fadeIn", 0), spec.get("fadeOut", 0)
    require(all(finite(n) for n in (start,end,fade_in,fade_out))
            and 0 <= start and end <= seconds + .0005 and end-start >= 1-1e-7,
            "원곡 범위 안에서 1초 이상 선택해 주세요.")
    require(min(fade_in,fade_out)>=0 and fade_in+fade_out<=end-start+1e-7,
            "페이드 길이의 합이 선택한 구간보다 길어요.")
    return dict(start=start,end=min(end,seconds),fadeIn=fade_in,fadeOut=fade_out)


def read(path, spec):
    with sf.SoundFile(path) as f:
        rate=f.samplerate
        start=round(spec["start"]*rate)
        end=min(len(f),round(spec["end"]*rate))
        require(0<=start<end)
        f.seek(start)
        y=f.read(end-start,dtype="float32",always_2d=True)
    for samples, reverse in ((spec["fadeIn"],False),(spec["fadeOut"],True)):
        n=min(len(y),round(samples*rate))
        if n:
            side=y[::-1] if reverse else y
            side[:n]*=(.5-.5*np.cos(np.linspace(0,np.pi,n)))[:,None]
    return y,rate


def source(app,db,ref,song=None):
    require(isinstance(ref,str))
    take=app.audio_row(db,ref,song)
    version=ref.split("/")[1]
    info=json.loads(take["output"])[version]
    wav=app.home/(ref+".wav")
    require(wav.is_file() and engine.cli.sha256(wav)==info["sha256"],
            "녹음 파일이 바뀌었거나 사라졌어요.")
    return take,info,wav


def trim_cast(folder,work,cast,spec):
    # Store time in the new recording's coordinates. A guest cut entirely out
    # of a song must not be credited as a performer of this excerpt.
    left,right=spec["start"],spec["end"]
    rows=[dict(row,start=round(max(left,row["start"])-left,6),
               end=round(min(right,row["end"])-left,6))
          for row in cast["lines"] if row["start"]<right and row["end"]>left]
    kept={}
    singers=[]
    for i,part in enumerate(cast["singers"]):
        path=folder/f"part-{i}.wav"
        require(path.is_file() and engine.cli.sha256(path)==part["sha256"],
                "가수별 보컬 파일을 확인해 주세요.")
        y,rate=read(path,spec)
        if np.max(np.abs(y))<.0001:
            continue
        kept[i]=len(singers)
        dest=work/f"part-{len(singers)}.wav"
        sf.write(dest,y,rate,subtype="PCM_16")
        singers.append(dict(part,file=dest.name,sha256=engine.cli.sha256(dest)))
    for r in rows:
        r["parts"]=[kept[i] for i in r["parts"] if i in kept]
    return dict(cast,singers=singers,lines=[r for r in rows if r["parts"]])


def save_take(app,data):
    song,ref,request=data["song"],data["ref"],data["request"]
    require(ID.fullmatch(song) and ID.fullmatch(request))
    with app.db() as db:
        prior=db.execute("SELECT * FROM takes WHERE request=?",(request,)).fetchone()
        if prior:
            require(prior["song"]==song and json.loads(prior["input"]).get("finish",{}).get("source")==ref)
            return dict(ref=prior["id"]+"/"+ref.split("/")[1])
        doc=db.execute("SELECT rev FROM docs WHERE kind='song' AND id=?",(song,)).fetchone()
        if not doc or doc["rev"]!=data["rev"]:
            raise Conflict("곡이 변경됐어요. 다시 열어 주세요.")
        take,info,wav=source(app,db,ref,song)
        item=json.loads(take["input"])
        require(not item.get("finish"),"다듬기 전 녹음에서 다시 시작해 주세요.")
        version=ref.split("/")[1]
        edit=window(data["edit"],info["seconds"])
        item["finish"]=dict(edit,source=ref,sha256=info["sha256"])
        ident=uid()
        with tempfile.TemporaryDirectory(dir=app.home) as td:
            work=Path(td)/"edit"
            work.mkdir()
            y,rate=read(wav,edit)
            dest=work/(version+".wav")
            sf.write(dest,y,rate,subtype="PCM_16")
            final=engine.inspect(dest)
            if "backing" in info:
                final["backing"]=info["backing"]
            if "ensemble" in info:
                final["ensemble"]=trim_cast(wav.parent,work,info["ensemble"],edit)
            (work/"input.json").write_text(pack(item),encoding="utf8")
            now=time.time()
            db.execute("INSERT INTO takes VALUES (?,?,?,?,?,?,?,?,?)",
                (ident,song,request,pack(item),"done",pack({version:final}),"",now,now))
            work.rename(app.home/ident)
    return dict(ref=ident+"/"+version)


def sequence(app,data):
    segments=data["segments"]
    require(ID.fullmatch(data["song"]) and isinstance(segments,list) and 1<=len(segments)<=32)
    clips=[]
    elapsed=0
    with app.db() as db:
        for seg in segments:
            _,info,path=source(app,db,seg["ref"],data["song"])
            a,b=seg["at"],seg["end"]
            require(finite(a) and finite(b) and 0<=a<b<=info["seconds"]+.0005)
            elapsed+=b-a
            require(elapsed<=600,"이어 듣기는 한 번에 10분까지 가능해요.")
            y,rate=read(path,dict(start=a,end=b,fadeIn=0,fadeOut=0))
            if rate!=44100:
                y=soxr.resample(y,rate,44100)
            clips.append(y if y.shape[1]==2 else np.repeat(y,2,axis=1))
    return np.concatenate(clips),44100


def audition(app,data):
    mode=data["mode"]
    if mode=="finish":
        with app.db() as db:
            _,info,wav=source(app,db,data["ref"],data["song"])
            y,rate=read(wav,window(data["edit"],info["seconds"]))
    elif mode=="sequence":
        y,rate=sequence(app,data)
    else:
        import album
        require(mode=="album")
        y,rate=album.audition(app,data)
    audio=BytesIO()
    sf.write(audio,y,rate,format="WAV",subtype="PCM_24" if mode=="album" else "PCM_16")
    return audio.getvalue()
