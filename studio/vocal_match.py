"""Local WeSpeaker timbre ranking. Recommendations never add training material."""
from pathlib import Path
import json
import sys
import threading
import numpy as np
import soundfile as sf
import soxr

from store import ROOT, require, uid
import vocal_review as review
import voice_jobs

WEIGHTS=ROOT/"models/voice/voxceleb_resnet34_LM.onnx"
VERSION="wespeaker34-v1"
_lock=threading.Lock()
_session=None


def unit(x):
    return x/max(float(np.linalg.norm(x)),1e-8)


def embed(audio, rate):
    global _session
    tools=str(ROOT/"runtime/speaker-tools")
    if tools not in sys.path:
        sys.path.insert(0,tools)
    import kaldi_native_fbank as kn
    import onnxruntime as ort
    if _session is None:
        options=ort.SessionOptions()
        options.intra_op_num_threads=3
        options.inter_op_num_threads=1
        _session=ort.InferenceSession(str(WEIGHTS),options,providers=["CPUExecutionProvider"])
    y=soxr.resample(audio.mean(axis=1),rate,16000)
    if len(y)<16000 or not np.isfinite(y).all() or np.max(abs(y))<.001:
        return None
    opts=kn.FbankOptions()
    opts.mel_opts.num_bins=80
    opts.frame_opts.dither=0
    opts.frame_opts.window_type="hamming"
    fbank=kn.OnlineFbank(opts)
    fbank.accept_waveform(16000,(y*32768).tolist())
    fbank.input_finished()
    feats=np.stack([fbank.get_frame(i) for i in range(fbank.num_frames_ready)])
    feats-=feats.mean(0)
    return unit(_session.run(None,{"feats":feats[None]})[0][0])


def vector(file, start=0, end=None):
    with sf.SoundFile(file) as f:
        f.seek(round(start*f.samplerate/10))
        frames=-1 if end is None else round((end-start)*f.samplerate/10)
        x=f.read(frames,dtype="float32",always_2d=True)
        return embed(x,f.samplerate)


def rank(refs, candidates):
    """Cosine proximity is a sorting signal, never an identity probability."""
    x=np.stack(refs)
    center=unit(x.mean(axis=0))
    # Each reference must be compared to a center that excludes that same voice clip.
    others=x.sum(0)-x
    loo=(others*x).sum(1)/np.maximum(1e-8,np.linalg.norm(others,axis=1))
    threshold=float(np.clip(np.percentile(loo,10),.55,.74))
    rows=[]
    for cut,v in candidates:
        if v is None:
            continue
        score=float(v@center)
        rows.append(dict(**cut,score=round(score,3),
                         recommended=bool(score>=threshold and cut["b"]-cut["a"]>=30)))
    rows.sort(key=lambda r:(not r["recommended"],-r["score"]))
    return dict(stage="done",count=len(refs),threshold=round(threshold,3),
                recommended=sum(r["recommended"] for r in rows),rows=rows)


def reference(body,trained):
    groups={}
    for f in body.get("materials",[]):
        name=f.get("asset","")
        key=f.get("excerpt","").partition("/")[0]
        if review.KEY.fullmatch(key) and voice_jobs.AUDIO.fullmatch(name):
            groups.setdefault(key,[]).append(name)
    explicit=body.get("referenceSource")
    if explicit and explicit in groups:
        return explicit,groups[explicit]
    # Prefer one original from the active voice. New selections on other videos
    # should not silently enter the reference set.
    shared={k:[a for a in assets if a in trained] for k,assets in groups.items()}
    for pool in (shared,groups):
        if pool:
            key=max(pool,key=lambda k:len(pool[k]))
            if len(pool[key])>=3:
                return key,pool[key]
    return None,[]


class Matcher:
    def __init__(self, app):
        self.app=app
        self.home=app.home/"timbre"/VERSION
        self.jobs={}
        self.lock=threading.Lock()

    def get(self,artist,key,retry=False):
        with self.app.db() as db:
            row=db.execute("""SELECT d.body FROM docs d JOIN vocal_sources s ON d.id=s.artist
                          WHERE s.artist=? AND s.key=? AND s.stage='ready'""",(artist,key)).fetchone()
            if not row:
                return dict(stage="none")
            body=json.loads(row["body"])
            match=voice_jobs.CUSTOM.fullmatch(body.get("voice",""))
            job=db.execute("SELECT inputs FROM voice_jobs WHERE id=? AND artist=? AND status='done'",
                           (match[1],artist)).fetchone() if match else None
            source,assets=reference(body,set(json.loads(job["inputs"])["assets"]) if job else set())
            if not source or body.get("hidden"):
                return dict(stage="none")
            origin=db.execute("SELECT title FROM vocal_sources WHERE artist=? AND key=?",(artist,source)).fetchone()
        info=dict(count=len(assets),source=source,title=origin["title"] if origin else "저장한 보컬")
        if source==key:
            return dict(info,stage="reference")
        signature=(artist,key,source,tuple(assets))
        with self.lock:
            if signature not in self.jobs or (retry and self.jobs[signature]["stage"]=="failed"):
                self.jobs[signature]=dict(info,stage="matching")
                threading.Thread(target=self.run,args=(signature,info),daemon=True).start()
            return self.jobs[signature]

    def cached(self,file,start=0,end=None):
        import hashlib
        stat=file.stat()
        token=hashlib.sha256(f"{file}:{stat.st_size}:{stat.st_mtime_ns}:{start}:{end}".encode()).hexdigest()
        cache=self.home/(token+".npy")
        if cache.exists():
            try:
                v=np.load(cache,allow_pickle=False)
                if v.shape==(256,) and np.isfinite(v).all():
                    return v
            except (OSError, ValueError):
                pass
        v=vector(file,start,end)
        if v is not None:
            tmp=self.home/(uid()+".npy")
            np.save(tmp,v)
            tmp.replace(cache)
        return v

    def run(self,signature,info):
        import traceback
        _,key,_,assets=signature
        try:
            with _lock:
                self.home.mkdir(parents=True,exist_ok=True)
                refs=[]
                for name in assets:
                    if self.app.stop.is_set():
                        return
                    v=self.cached(self.app.home/"assets"/name)
                    if v is not None:
                        refs.append(v)
                require(len(refs)>=3,"소리가 있는 기준 구간이 3개 이상 필요해요.")
                candidates=[]
                for t in review.manifest(key)["tracks"]:
                    file=review.directory(key)/f'{t["id"]}-vocal.wav'
                    for c in t["clips"]:
                        if self.app.stop.is_set():
                            return
                        cut=dict(track=t["id"],a=c["a"],b=c["b"])
                        candidates.append((cut,self.cached(file,c["a"],c["b"])))
                result={**info,**rank(refs,candidates)}
        except Exception:
            traceback.print_exc()
            result=dict(info,stage="failed")
        with self.lock:
            self.jobs[signature]=result
