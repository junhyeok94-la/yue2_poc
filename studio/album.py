"""Local, non-destructive album masters. Every export gets a new directory."""
import json
import math
import re
import zipfile

import numpy as np
import pyloudnorm as pyln
import soundfile as sf
import soxr
from PIL import Image
from scipy.signal import resample_poly

from engine import cli
from store import uid, require

RATE = 44100


def peak(y):
    return max(float(np.max(np.abs(resample_poly(y[i:i+RATE*15], 4, 1, axis=0))))
               for i in range(0,len(y),RATE*15))


def master(source, target, level, trim):
    audio, rate = sf.read(source, dtype="float32", always_2d=True)
    if rate != RATE:
        audio = soxr.resample(audio,rate,RATE,quality="VHQ")
    if audio.shape[1]==1:
        audio = np.repeat(audio,2,axis=1)
    meter = pyln.Meter(RATE)
    start = float(meter.integrated_loudness(audio))
    require(math.isfinite(start) and -24<=level<=-12 and -12<=trim<=12)
    gain = min(level+trim-start, -1.2-20*math.log10(peak(audio)))
    audio *= 10**(gain/20)
    sf.write(target, audio, RATE, subtype="PCM_24")
    result, _ = sf.read(target, dtype="float32", always_2d=True)
    final = float(meter.integrated_loudness(result))
    dbtp = 20*math.log10(peak(result))
    require(math.isfinite(final) and dbtp < -1, "마스터 음량 또는 피크 검사에 실패했어요.")
    return dict(originalLUFS=round(start,2), gain=round(gain,2), measuredLUFS=round(final,2),
                peakDBTP=round(dbtp,2), sha256=cli.sha256(target))


def export(app, data):
    with app.db() as db:
        row = db.execute("SELECT * FROM docs WHERE id=? AND kind='album'", (data["id"],)).fetchone()
        require(row and row["rev"]==data["rev"], "저장된 음반을 다시 열어주세요.")
        album = json.loads(row["body"])
        require(album["tracks"], "수록곡을 먼저 담아 주세요.")
        sources = [app.audio_row(db,ref) for ref in album["tracks"]]
    key = uid()
    folder = app.home / "exports" / key
    folder.mkdir(parents=True)
    cover = data["cover"]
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
        info = master(wav,folder/file,float(album.get("level",-16)),float(settings.get("trim",0)))
        tracks.append(dict(title=title,credit=credit,file=file,source=ref,lyrics=lyrics,master=info,
                           engine=params["engine"],seed=params["seed"],model=params.get("model"),
                           voice=params["voice"] if ref.endswith("/mix") else "",lead=ref==album.get("lead")))
        if cast:
            tracks[-1]["participants"]=[{k:v for k,v in s.items() if k not in ("file","sha256")}
                                         for s in cast["singers"]]
            tracks[-1]["parts"]=cast["lines"]
        booklet.extend(["",f"{n:02d}  {title}",credit,"",lyrics])
    (folder / "booklet.txt").write_text("\n".join(booklet),encoding="utf-8-sig")
    manifest=dict(album={k:v for k,v in album.items() if k not in ("tracks","settings","history","cover")},
                  revision=row["rev"],tracks=tracks)
    (folder / "album.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf8")
    files=list(folder.iterdir())
    with zipfile.ZipFile(folder / "album.tmp","w") as z:
        for path in files:
            z.write(path,path.name)
    (folder / "album.tmp").replace(folder / "album.zip")
    return dict(key=key,tracks=tracks)
