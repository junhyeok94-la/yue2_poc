"""Local, non-destructive album masters. Every export gets a new directory."""
import json
import math
from pathlib import Path
import re
import tempfile
import zipfile

import numpy as np
import pyloudnorm as pyln
import soundfile as sf
import soxr
from PIL import Image
from scipy.ndimage import uniform_filter1d, maximum_filter1d
from scipy.signal import resample_poly, lfilter

from engine import cli
from store import uid, require

RATE = 44100


def peak(y):
    return max(float(np.max(np.abs(resample_poly(y[i:i+RATE*15], 4, 1, axis=0))))
               for i in range(0,len(y),RATE*15))


def compress(audio, amount):
    """Stereo-linked gain reduction. The meter and ceiling follow the compressor."""
    require(type(amount) is int and 0<=amount<=2,"압축 강도를 확인해 주세요.")
    if not amount:
        return 0.
    threshold,ratio=((-16,1.6),(-21,2.5))[amount-1]
    energy=np.mean(audio**2,axis=1,dtype="float64")
    power=uniform_filter1d(energy,round(RATE*.020))
    db=10*np.log10(np.maximum(power,1e-10))
    reduction=np.maximum(0,db-threshold)*(1-1/ratio)
    # A short lookahead and hold, followed by a 90ms release. No time shift.
    held=maximum_filter1d(reduction,round(RATE*.04))
    alpha=np.exp(-1/(RATE*.09))
    tail=lfilter([1-alpha],[1,-alpha],held)
    gain=uniform_filter1d(np.maximum(held,tail),round(RATE*.012))
    audio*=np.power(10.,-gain/20)[:,None]
    return round(float(np.max(gain)),2)


def process(source, level, trim, compression=0):
    audio, rate = sf.read(source, dtype="float32", always_2d=True)
    if rate != RATE:
        audio = soxr.resample(audio,rate,RATE,quality="VHQ")
    if audio.shape[1]==1:
        audio = np.repeat(audio,2,axis=1)
    meter = pyln.Meter(RATE)
    start = float(meter.integrated_loudness(audio))
    require(math.isfinite(start) and -24<=level<=-12 and -12<=trim<=12)
    reduction=compress(audio,compression)
    after=float(meter.integrated_loudness(audio)) if compression else start
    require(math.isfinite(after),"무음 구간은 마스터로 만들 수 없어요.")
    gain = min(level+trim-after, -1.2-20*math.log10(peak(audio)))
    audio *= 10**(gain/20)
    return audio,dict(originalLUFS=round(start,2),gain=round(gain,2),compression=compression,
                      reductionDB=reduction,targetLUFS=level+trim)


def master(source, target, level, trim, compression=0):
    audio,info=process(source,level,trim,compression)
    sf.write(target, audio, RATE, subtype="PCM_24")
    result, _ = sf.read(target, dtype="float32", always_2d=True)
    final = float(pyln.Meter(RATE).integrated_loudness(result))
    dbtp = 20*math.log10(peak(result))
    require(math.isfinite(final) and dbtp < -1, "마스터 음량 또는 피크 검사에 실패했어요.")
    return dict(info,measuredLUFS=round(final,2),
                peakDBTP=round(dbtp,2), sha256=cli.sha256(target))


def audition(app,data):
    """Audition actual exports, source audio, or the same DSP used for a new print."""
    from finish import source
    index=data["index"]
    pair=data.get("pair",False)
    mode=data["variant"]
    require(type(index) is int and index>=0 and type(pair) is bool and mode in ("source","master","preview"))
    files=[]
    with app.db() as db:
        doc=db.execute("SELECT * FROM docs WHERE id=? AND kind='album'",(data["id"],)).fetchone()
        require(doc and doc["rev"]==data["rev"],"음반을 다시 열어 주세요.")
        album=json.loads(doc["body"])
        require(not album.get("hidden") and index+int(pair)<len(album["tracks"]))
        for i in range(index,index+1+int(pair)):
            ref=album["tracks"][i]
            if mode=="master":
                key=album.get("exportKey","")
                require(re.fullmatch("[a-f0-9]{32}",key),"마스터를 먼저 출력해 주세요.")
                path=app.home/"exports"/key/f"{i+1:02d}.wav"
                require(path.is_file(),"출력한 마스터를 찾을 수 없어요.")
            else:
                _,_,path=source(app,db,ref)
            files.append((path,ref))
    clips=[]
    for n,(path,ref) in enumerate(files):
        if mode=="preview":
            params=data.get("settings",{}).get(ref,album.get("settings",{}).get(ref,{}))
            y,_=process(path,float(data.get("level",album.get("level",-16))),
                        float(params.get("trim",0)),params.get("compression",0))
        else:
            with sf.SoundFile(path) as stream:
                rate=stream.samplerate
                if pair and not n:
                    stream.seek(max(0,len(stream)-8*rate))
                y=stream.read(8*rate if pair else -1,dtype="float32",always_2d=True)
            if rate!=RATE:
                y=soxr.resample(y,rate,RATE,quality="VHQ")
            if y.shape[1]==1:
                y=np.repeat(y,2,axis=1)
        clips.append((y[:8*RATE] if n else y[-8*RATE:]) if pair else y)
    return np.concatenate(clips),RATE


def export(app, data):
    with app.db() as db:
        row = db.execute("SELECT * FROM docs WHERE id=? AND kind='album'", (data["id"],)).fetchone()
        require(row and row["rev"]==data["rev"], "저장된 음반을 다시 열어주세요.")
        album = json.loads(row["body"])
        if "settings" in data:
            # Print from a snapshot. The client commits these settings alongside
            # the new export key only after all masters have passed verification.
            require(isinstance(data["settings"],dict) and set(data["settings"])==set(album["tracks"]))
            album["settings"]=data["settings"]
            album["level"]=data["level"]
        require(not album.get("hidden") and album["tracks"], "수록곡을 먼저 담아 주세요.")
        sources = [app.audio_row(db,ref) for ref in album["tracks"]]
    root=app.home/"exports"
    root.mkdir(parents=True,exist_ok=True)
    key=uid()
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        folder=Path(tmp)/"album"
        folder.mkdir()
        tracks=write_album(app,folder,data["cover"],album,sources,row["rev"])
        with app.db() as db:
            current=db.execute("SELECT rev FROM docs WHERE id=?",(data["id"],)).fetchone()
            require(current and current["rev"]==row["rev"],"음반이 바뀌었어요. 수록곡을 다시 확인해 주세요.")
            folder.rename(root/key)
    return dict(key=key,tracks=tracks)


def write_album(app,folder,cover,album,sources,revision):
    require(re.fullmatch(r"[a-f0-9]{32}\.png",cover))
    with Image.open(app.home / "assets" / cover) as image:
        require(image.size == (1600,1600))
        image.convert("RGB").save(folder / "cover.png")
    booklet = [album["title"],album.get("artist",""),album.get("intro","")]
    tracks = []
    for n,(ref,take) in enumerate(zip(album["tracks"],sources),1):
        params = json.loads(take["input"])
        settings = album["settings"].get(ref,{})
        title = settings.get("title") or params["title"]
        lyrics = settings.get("lyrics", params["lyrics"])
        cast = (json.loads(take["output"])["mix"].get("ensemble") if ref.endswith("/mix") else None)
        credit = settings.get("credit","")
        if cast and not credit.strip():
            credit=" · ".join(f"{s['name']} ({s['role']} v{s['version']})" for s in cast["singers"])
        file = f"{n:02d}.wav"
        wav = app.home / (ref+".wav")
        require(wav.is_file(), f"{n}번 원본을 찾을 수 없어요.")
        require(cli.sha256(wav)==json.loads(take["output"])[ref.split("/")[1]]["sha256"],
                f"{n}번 원본 파일이 변경됐어요.")
        info = master(wav,folder/file,float(album.get("level",-16)),float(settings.get("trim",0)),
                      settings.get("compression",0))
        tracks.append(dict(title=title,credit=credit,file=file,source=ref,lyrics=lyrics,master=info,
                           engine=params["engine"],seed=params["seed"],model=params.get("model"),
                           voice=params["voice"] if ref.endswith("/mix") else "",lead=ref==album.get("lead")))
        if "finish" in params:
            tracks[-1]["finish"]=params["finish"]
        if ref.endswith("/mix"):
            tracks[-1]["voiceVersion"]=params.get("voiceVersion",params["voice"])
        if cast:
            tracks[-1]["participants"]=[{k:v for k,v in s.items() if k not in ("file","sha256")}
                                         for s in cast["singers"]]
            tracks[-1]["parts"]=cast["lines"]
            if "finish" in params:
                first=cast["singers"][0] if cast["singers"] else {}
                tracks[-1].update(voice=first.get("voice",""),voiceVersion=first.get("voiceVersion",""))
        booklet.extend(["",f"{n:02d}  {title}",credit,"",lyrics])
    (folder / "booklet.txt").write_text("\n".join(booklet),encoding="utf-8-sig")
    manifest=dict(album={k:v for k,v in album.items() if k not in ("tracks","settings","history","cover","plans","direction","exportKey","hidden")},
                  revision=revision,tracks=tracks)
    (folder / "album.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf8")
    files=list(folder.iterdir())
    with zipfile.ZipFile(folder / "album.tmp","w") as z:
        for path in files:
            z.write(path,path.name)
    (folder / "album.tmp").replace(folder / "album.zip")
    return tracks
