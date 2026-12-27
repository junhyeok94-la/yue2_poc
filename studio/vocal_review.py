"""Index local separated performances and copy only user-selected vocal excerpts."""
import json
from pathlib import Path
import re

import numpy as np
import soundfile as sf

from store import ROOT, Conflict, require, uid

HOME = ROOT / "outputs/vocal-import"
KEY = re.compile(r"(?:[a-zA-Z0-9_-]{11}|[a-f0-9]{32})")
RATE = 44100
TICK = RATE // 10


def directory(key):
    require(isinstance(key, str) and KEY.fullmatch(key))
    folder = HOME / key
    require(folder.resolve().parent == HOME.resolve())
    return folder


def catalog():
    items = []
    for path in HOME.glob("*/review.json"):
        if KEY.fullmatch(path.parent.name):
            info = json.loads(path.read_text("utf8"))
            items.append(dict(key=path.parent.name, title=info["title"], tracks=len(info["tracks"])))
    return items


def manifest(key):
    path = directory(key) / "review.json"
    require(path.is_file(), "보컬 분리가 아직 끝나지 않았어요.")
    return json.loads(path.read_text("utf8"))


def windows(vocals, mix):
    """Find consecutive phrases near dips. All boundaries are editable deciseconds."""
    def level(x):
        return np.sqrt(np.mean(x.reshape(len(x)//TICK,-1)**2,axis=1))
    v, m = level(vocals),level(mix)
    peak = max(float(np.percentile(v,95)),.001)
    activity = v > max(.0015,peak*.065)
    # Fill short rests, keeping natural breaks between longer phrases.
    idx = np.flatnonzero(activity)
    regions = np.split(idx,np.where(np.diff(idx)>7)[0]+1)
    cuts = []
    for region in regions:
        if len(region)<15:
            continue
        a,b = max(0,int(region[0])-2),min(len(v),int(region[-1])+3)
        while b-a>=15:
            if b-a>140:
                candidates=np.arange(a+62,min(a+125,b-22))
                cost=(v[candidates-1]+v[candidates])/peak + .18*np.abs(candidates-a-95)/50
                end=int(candidates[np.argmin(cost)])
            else:
                end=b
            voiced=activity[a:end]
            presence=float(voiced.mean())
            ratio=float(np.median(v[a:end]/(m[a:end]+.0001)))
            if voiced.sum()>=12:
                cuts.append(dict(a=a,b=end,score=presence*.6+min(1,ratio)*.4))
            a=end
    eligible=[c for c in cuts if 40<=c["b"]-c["a"]<=140]
    top=max(eligible or cuts,key=lambda c:c["score"],default=None)
    return [dict(a=c["a"],b=c["b"],pick=c is top) for c in cuts]


def sections(info, title, length):
    """Keep song boundaries where available and limit waveform memory for long recordings."""
    chapters=info.get("chapters") or [dict(title=title,start_time=0,end_time=length/10)]
    for chapter in chapters:
        name=chapter.get("title") or title
        if "오프닝" in name and len(chapters)>1:
            continue
        start=max(0,round(chapter["start_time"]*10))
        end=min(round(chapter["end_time"]*10),length)
        part=1
        while end-start>=15:
            stop=start+1800 if end-start>3000 else end
            label=name if part==1 and stop==end else f"{name} · {part}"
            yield label.replace("11;11","11:11"),start,stop
            start=stop
            part+=1


def prepare(key,title,folder=None,cancel=None):
    folder=folder or directory(key)
    info=json.loads((folder/"source.info.json").read_text("utf8"))
    require(info["id"]==key)
    tracks=[]
    with sf.SoundFile(folder/"source.wav") as src, sf.SoundFile(folder/"vocals.wav") as voice:
        require(src.samplerate==voice.samplerate==RATE and len(src)==len(voice))
        require(abs(len(src)/RATE-info["duration"])<1)
        for label,start,end in sections(info,title,len(src)//TICK):
            if cancel and cancel.is_set():
                from engine import Cancelled
                raise Cancelled()
            num=len(tracks)+1
            data=[]
            for name,file in (("mix",src),("vocal",voice)):
                file.seek(start*TICK)
                y=file.read((end-start)*TICK,dtype="float32",always_2d=True)
                require(np.isfinite(y).all())
                sf.write(folder/f"{num}-{name}.wav",y,RATE,subtype="PCM_16")
                data.append(y)
            mix,vocal=data
            values=np.max(abs(vocal.reshape(-1,TICK//2*vocal.shape[1])),axis=1)
            peaks=np.rint(100*np.sqrt(values/max(.01,float(values.max())))).astype(int).tolist()
            tracks.append(dict(id=num,title=label,start=start,
                               length=end-start,wave=peaks,clips=windows(vocal,mix)))
    require(tracks and any(max(t["wave"])>0 for t in tracks),"선별할 보컬이 없어요. 다른 음원을 확인해 주세요.")
    tmp=folder/"review.tmp"
    tmp.write_text(json.dumps(dict(key=key,title=title,tracks=tracks),ensure_ascii=False),"utf8")
    tmp.replace(folder/"review.json")


def checked(key,cuts):
    require(isinstance(cuts,list) and 1<=len(cuts)<=200,"구간을 1~200개 골라 주세요.")
    tracks=manifest(key)["tracks"]
    total=0
    seen={}
    result=[]
    for cut in cuts:
        require(isinstance(cut,dict))
        i,a,b=(cut.get(k) for k in ("track","a","b"))
        require(all(type(n) is int for n in (i,a,b)) and 1<=i<=len(tracks))
        t=tracks[i-1]
        require(0<=a<b<=t["length"] and b-a>=15,"한 구간은 최소 1.5초예요.")
        ranges=seen.setdefault(i,[])
        require(all(end<=a or start>=b for start,end in ranges),"선택한 구간이 겹쳐요.")
        ranges.append((a,b))
        total+=b-a
        result.append((i,a,b,t))
    require(total<=6000,"한 번에 최대 10분까지 담을 수 있어요.")
    return result


def save_cuts(app,request):
    key=request["key"]
    replace=request.get("replace") is True
    cuts=[] if replace and request["cuts"]==[] else checked(key,request["cuts"])
    folder=directory(key)
    require((folder/"review.json").is_file())
    artist=request["artist"]
    dest=app.home/"assets"
    dest.mkdir(exist_ok=True)
    def stamp(t):
        return f"{t//600:02}:{t%600/10:04.1f}"
    created=[]
    try:
        with app.db() as db:
            row=db.execute("SELECT rev,body FROM docs WHERE kind='artist' AND id=?",(artist,)).fetchone()
            require(row,"가수를 먼저 등록해 주세요.")
            if row["rev"]!=request["rev"]:
                raise Conflict("가수 자료가 변경됐어요. 새로고침 후 다시 담아 주세요.")
            doc=json.loads(row["body"])
            require(not doc.get("hidden"))
            files=doc.setdefault("materials",[])
            from vocal_imports import attach
            attach(db,artist,key)
            known={f.get("excerpt"):f["asset"] for f in files if f.get("excerpt")}
            selected=[]
            for i,a,b,track in cuts:
                ref=f"{key}/{i}/{a}/{b}"
                if ref not in known:
                    with sf.SoundFile(folder/f"{i}-vocal.wav") as source:
                        require(source.samplerate==RATE and len(source)>=b*TICK)
                        source.seek(a*TICK)
                        y=source.read((b-a)*TICK,dtype="float32")
                    require(np.max(abs(y))>.001,track["title"]+"에 소리가 없는 구간이 있어요.")
                    name=uid()+".wav"
                    created.append(dest/name)
                    sf.write(dest/name,y,RATE,subtype="PCM_16")
                    files.append(dict(asset=name,excerpt=ref,
                        name=f'{track["title"]} · {stamp(track["start"]+a)}–{stamp(track["start"]+b)} · 분리 보컬'))
                    known[ref]=name
                selected.append(known[ref])
            removed=0
            if replace:
                keep=set(selected)
                doc["materials"]=[f for f in files if not f.get("excerpt","").startswith(key+"/") or f["asset"] in keep]
                removed=len(files)-len(doc["materials"])
            rev=app.save(db,artist,"artist",row["rev"],doc) if created or removed else row["rev"]
    except Exception:
        for path in created:
            path.unlink(missing_ok=True)
        raise
    return dict(rev=rev,added=len(created),removed=removed,assets=selected)


if __name__=="__main__":
    import sys
    prepare(*sys.argv[1:])
