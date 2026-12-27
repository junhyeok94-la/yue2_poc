"""Run in a disposable process to release CUDA memory immediately after a take."""
import argparse
import json
from pathlib import Path
import sys
import re

import numpy as np
import soundfile as sf
import soxr
from scipy.ndimage import uniform_filter1d
from scipy.signal import butter, sosfiltfilt
from pitch_track import stabilize, suspect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "chorus"))
from voice import Voice


def convert(folder, key, *, articulation=False, keep_backing=False, auto_backing=False, ensemble=False):
    vocal, rate = sf.read(folder / "vocals.wav", always_2d=True, dtype="float32")
    base, hz = sf.read(folder / "instrumental.wav", always_2d=True, dtype="float32")
    if hz != rate or rate != 44100 or len(base) != len(vocal):
        raise ValueError("Stem mismatch")
    if keep_backing or auto_backing:
        from backing import isolate, route
        solo = isolate(vocal)
        if auto_backing:
            solo, report = route(vocal, solo)
        base += vocal - solo
        vocal = solo
    if ensemble:
        plan=json.loads((folder/"input.json").read_text("utf8"))["ensemble"]
        rows=json.loads((folder/"alignment.json").read_text("utf8"))
        mix=render_parts(folder,vocal,rate,base,plan["singers"],rows,articulation)
    else:
        lead=render_lead(folder,key,vocal,rate,articulation)
        mix=base+lead[:,None]
        mix *= min(1, .91 / np.max(np.abs(mix)))
    if not np.isfinite(mix).all():
        raise ValueError("Non-finite audio")
    sf.write(folder / "rendering.wav", mix, rate)
    if auto_backing:
        (folder / "backing.json").write_text(json.dumps(report), encoding="utf8")


def render_lead(folder,key,vocal,rate,articulation,intervals=(),shift=0):
    lab=folder.parent.parent/"voice-test"
    if not lab.exists():
        lab=ROOT/"outputs/voice-test"
    if match := re.fullmatch(r"rvc-([a-f0-9]{32})",key):
        voice = folder.parent / "voices" / match[1]
        model = Voice(voice/"model.pth",voice/"bank.pt")
    elif key == "guest-1":
        guest=lab/"duet"
        model=Voice(guest/"guest-320.pth",guest/"guest-bank.pt")
    elif key == "seoyun-1":
        run=lab/"casting/runs/20261226-145434-c9fd"
        model=Voice(run/"rain-320.pth",run/"rain-bank.pt")
    else:
        raise ValueError("Unknown voice")
    torch = model.t
    ref = sosfiltfilt(butter(4, 50, "highpass", fs=rate, output="sos"), vocal.mean(1)).astype("float32")
    x = soxr.resample(ref, rate, 16000)
    # Context at both ends keeps the pitch detector off chunk boundaries.
    hop = 16000 * 20
    padded = np.pad(x, (16000, 16160), mode="reflect")
    frames = np.zeros((len(x) + 159) // 160, dtype="float32")
    parts = []
    stereo = None
    with torch.inference_mode():
        for start in range(0, len(x), hop):
            n = min(hop, len(x) - start)
            block = padded[start:start + ((n + 159) // 160) * 160 + 32000].copy()
            if np.max(np.abs(block)) < .001:
                parts.append(np.zeros(round(n * 2.5), dtype="float32"))
                continue
            block *= .9 / np.max(np.abs(block))
            pitch = model.pitch.infer_from_audio(block, thred=.03)[:len(block)//160]
            if suspect(pitch) and vocal.shape[1]==2:
                if stereo is None:
                    filtered=sosfiltfilt(butter(4,50,"highpass",fs=rate,output="sos"),vocal,axis=0)
                    stereo=np.pad(soxr.resample(filtered.astype("float32"),rate,16000),
                                  ((16000,16160),(0,0)),mode="reflect")
                channels=[]
                for k in (0,1):
                    side=stereo[start:start+len(block),k].copy()
                    side*=.9/max(.001,np.max(np.abs(side)))
                    channels.append(model.pitch.infer_from_audio(side,thred=.03)[:len(pitch)])
                fixed=stabilize(pitch,*channels)
                print("pitch guard",start//16000,"changed frames",np.count_nonzero(pitch!=fixed))
                pitch=fixed
            if shift:
                seconds=start/16000+np.arange(len(pitch))*.01-1
                for begin,end in intervals:
                    pitch[(seconds>=begin)&(seconds<end)] *= 2**(shift/12)
            # Drop the pitch detector's one-second context. Silent chunks stay zero.
            frames[start // 160:start // 160 + len(pitch) - 200] = pitch[100:-100]
            audio = model.sing(model.features(block), pitch, False)[40000:-40000]
            parts.append(audio[:round(n * 2.5)])
    lead = soxr.resample(np.concatenate(parts), 40000, rate)
    lead = np.pad(lead, (0, max(0, len(ref)-len(lead))))[:len(ref)]
    def env(y):
        return np.sqrt(np.maximum(0, uniform_filter1d(y*y, rate//3)))
    level = env(ref)
    lead *= np.minimum(4, level / (env(lead) + .0001)) * np.clip(level / .002, 0, 1)
    if np.max(np.abs(lead)) < .001:
        raise ValueError("No converted vocals")
    if articulation:
        from articulation import corrected_lead
        lead = corrected_lead(vocal, lead, frames)
    return lead


def part_weight(rows,index,length,rate):
    # Apply a short cosine fade in the breath, never cut the input to RVC.
    weight=np.zeros(length,dtype="float32")
    for row in rows:
        left,right=round(row["start"]*rate),round(row["end"]*rate)
        if index in row["parts"]:
            weight[left:right]=1/np.sqrt(len(row["parts"]))
    if index==0:
        weight[:round(rows[0]["start"]*rate)]=1
    for row in rows:
        at=round(row["start"]*rate)
        half=min(round(.04*rate),at,length-at,round((row["end"]-row["start"])*rate/2))
        if half and weight[at-1]!=weight[at]:
            a,b=weight[at-1],weight[at]
            weight[at-half:at+half]=a+(b-a)*(.5-.5*np.cos(np.linspace(0,np.pi,2*half)))
    return weight


def render_parts(folder,vocal,rate,base,singers,rows,articulation):
    for i,row in enumerate(rows):
        row["end"]=rows[i+1]["start"] if i+1<len(rows) else len(vocal)/rate
        row["quiet"]=bool(np.max(abs(vocal[round(row["start"]*rate):round(row["end"]*rate)]))<.01)
    stems=[]
    mix=base.copy()
    for i,s in enumerate(singers):
        together=[(r["start"],r["end"]) for r in rows if i in r["parts"] and len(r["parts"])>1]
        lead=render_lead(folder,s["voice"],vocal,rate,articulation,together,s["shift"])
        lead*=part_weight(rows,i,len(lead),rate)*10**(s["gain"]/20)
        if not np.isfinite(lead).all() or np.max(abs(lead))<.0001:
            raise ValueError(s["name"]+" 파트에서 보컬이 들리지 않아요. 시간을 확인해 주세요.")
        mix+=lead[:,None]
        stems.append(lead)
    scale=.91/max(.91,np.max(abs(mix)),*(np.max(abs(x)) for x in stems))
    for i,(s,stem) in enumerate(zip(singers,stems)):
        s["file"]=f"part-{i}.wav"
        sf.write(folder/s["file"],stem*scale,rate)
    report=dict(singers=singers,lines=rows,scale=float(scale))
    (folder/"ensemble.json").write_text(json.dumps(report,ensure_ascii=False),"utf8")
    return mix*scale


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("key")
    parser.add_argument("--articulation", action="store_true")
    parser.add_argument("--ensemble",action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--keep-backing", action="store_true")
    mode.add_argument("--auto-backing", action="store_true")
    convert(**vars(parser.parse_args()))
