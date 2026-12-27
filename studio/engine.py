"""Local audio adapters. Only fixed executable and model paths are accepted."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import json
import time
from urllib.request import Request, urlopen

import numpy as np
import soundfile as sf
import soxr

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from music_studio import cli, score
import performance

CONFIG = cli.read_json(ROOT / "config/example.json")
MINI = ROOT / "models/minimax-music3"
EXE = cli.resolve(CONFIG["executable"])
DEFAULT = "Korean, contemporary pop, warm intimate vocals, piano, mellow groove"
VOICES = {"seoyun-1": "20261226-145434-c9fd", "guest-1": "guest-320"}
PROFILES = {
    "yue2": dict(model=CONFIG["model"], vae=CONFIG["vae"], revision=CONFIG["model_revision"], steps=8),
    "minimax": dict(model="language_model_q4_0.gguf", depth="rvq_depth_decoder_q8_0.gguf",
                    flow="transformer_q4_0.gguf", revision="46fe77f8bb395ccdbe797d784225f7b84866e7ce", steps=30)
}
GPU = threading.Lock()
ARTICULATION = "rvc-v2-articulation-5"
CHAT_MODELS = {"qwen3:8b":threading.Event(),"gemma4:12b":threading.Event()}
EMBED_LOADED = threading.Event()


def free_chat_memory(keep=None):
    for model,flag in (*CHAT_MODELS.items(),("bge-m3",EMBED_LOADED)):
        if not flag.is_set() or model==keep or (keep and model=="bge-m3"):
            continue
        request = Request("http://127.0.0.1:11434/api/generate",
                          json.dumps(dict(model=model,keep_alive=0,stream=False)).encode(),
                          {"Content-Type":"application/json"})
        try:
            with urlopen(request, timeout=30) as response:
                response.read()
        except OSError:
            pass  # Ollama is optional for music generation.
        flag.clear()


def vocal_settings(song):
    if not song.get("voice"):
        return {}
    return dict(voiceProcessing=ARTICULATION, backingMode="auto")


def snapshot(song, revision, seed):
    family = song["engine"]
    profile = PROFILES[family]
    item = dict(title=song["title"].strip() or "제목 없는 곡", lyrics=song["lyrics"],
                style=song["style"].strip() or DEFAULT, engine=family, seed=seed,
                cot="full" if family == "yue2" else "off",
                threads=4, timeout=3600, runtime=CONFIG["engine_version"], revisionId=revision,
                directions=song.get("directions", []), brief=song.get("brief",""), cues=song.get("cues",[]),
                voice=song.get("voice", ""), **profile,
                **vocal_settings(song))
    if family == "yue2" and any(p["notes"] for p in performance.parts(item)):
        item["applyDirections"] = song.get("applyDirections", True)
        if item["applyDirections"]:
            item["performance"] = performance.VERSION
    cli.validate_input(item)
    return item


def command(item, wav):
    cli.validate_input(item)
    if not EXE.is_file():
        raise ValueError("audio.cpp 실행 파일이 없어요.")
    if item["engine"] == "yue2":
        cli.preflight(CONFIG)
        return cli.build_command(CONFIG, item, wav)
    missing = [name for name in (item["model"], item["depth"], item["flow"], "vocoder.gguf",
                                  "condition_encoder.gguf", "config.json") if not (MINI / name).is_file()]
    if missing:
        raise ValueError("MiniMax 파일을 찾지 못했어요. " + ", ".join(missing))
    return [str(EXE), "--task", "gen", "--family", "minimax_music3", "--model", str(MINI),
            "--backend", "cuda", "--threads", "4", "--text", item["style"],
            "--request-option", "lyrics=" + item["lyrics"], "--request-option", "seed=" + str(item["seed"]),
            "--request-option", "duration_sec=300", "--request-option", "num_inference_steps=30",
            "--out", str(wav), "--out-format", "pcm16", "--log", "--session-option",
            "minimax_music3.rvq_depth_decoder_gguf=" + item["depth"],
            "--session-option", "minimax_music3.mem_saver=true"]


def inspect(path):
    info = cli.inspect_wav(path)
    if info["duration_seconds"] < 1 or info["sample_width"] != 2 or info["channels"] not in (1, 2):
        raise ValueError("WAV 길이 또는 형식을 확인해 주세요.")
    peak = 0
    for block in sf.blocks(path, blocksize=65536, dtype="float32"):
        if not np.isfinite(block).all():
            raise ValueError("잘못된 오디오 샘플이 있어요.")
        peak = max(peak, float(np.max(np.abs(block))))
    if peak < .001:
        raise ValueError("소리가 없는 파일이에요.")
    return dict(seconds=info["duration_seconds"], rate=info["sample_rate"], peak=peak, sha256=cli.sha256(path))


class Cancelled(Exception):
    pass


def run(cmd, folder, cancel, timeout=3600):
    with (folder / "engine.log").open("ab") as log:
        proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, cwd=ROOT,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            deadline = time.monotonic() + timeout
            while proc.poll() is None:
                if cancel.wait(.2):
                    raise Cancelled()
                if time.monotonic() >= deadline:
                    raise TimeoutError("실행 제한 시간을 넘겼어요.")
            if proc.returncode:
                raise RuntimeError(f"엔진이 중단됐어요 ({proc.returncode}). 실행 기록을 확인해 주세요.")
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait()


def separate(raw, folder, cancel, log_folder=None):
    y, rate = sf.read(raw, dtype="float32", always_2d=True)
    if y.shape[1]==1:
        y=np.repeat(y,2,axis=1)
    sf.write(folder / "source.wav", soxr.resample(y, rate, 44100), 44100)
    separate_pcm(folder, cancel, log_folder)


def separate_pcm(folder, cancel, log_folder=None):
    run([str(EXE), "--task", "sep", "--family", "bs_roformer", "--model",
         str(ROOT / "models/voice/bs-roformer-ep368-q8_0.gguf"), "--session-option",
         "num_overlap=2", "--audio", str(folder / "source.wav"), "--out-dir", str(folder),
         "--backend", "cuda", "--threads", "4", "--log"], log_folder or folder, cancel)


def score_info(folder):
    saved = score.read(folder)
    if not saved or saved["source"] != "generated":
        raise ValueError("YuE2가 ABC 악보를 저장하지 못했어요. 다시 시도해 주세요.")
    headers = score.inspect(saved["abc"])["headers"]
    return dict(headers=headers, sha256=cli.sha256(folder / "score.abc"))


def base_score(folder, item, cancel):
    if item.get("baseABC"):
        return item["baseABC"]
    saved = folder / "base.abc"
    if not saved.exists():
        # This runtime emits its composition alongside the first full render.
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            draft = Path(tmp) / "draft.wav"
            run(command(item, draft), folder, cancel)
            inspect(draft)
            score_info(draft.parent)
            abc = draft.parent / "score.abc"
            score.validate_abc(abc.read_text(encoding="utf8"))
            abc.replace(saved)
    return saved.read_text(encoding="utf8")


def directed_input(folder, item, cancel):
    """Compile approved cues once per take. A retry reuses the same model interpretation."""
    plan_file = folder / "performance.json"
    if not plan_file.exists():
        base = base_score(folder, item, cancel)
        run([sys.executable, "-X", "utf8", str(ROOT / "studio/performance.py"), str(folder)],
            folder, cancel, timeout=240)
        plan = cli.read_json(folder / "plan.json")
        abc = performance.modify(base, plan)
        score.validate_abc(abc)
        plan["abc"] = abc
        cli.save_json(folder / "performance.tmp",plan)
        (folder / "performance.tmp").replace(plan_file)
    plan = cli.read_json(plan_file)
    (folder / "input.abc").write_text(plan["abc"], encoding="utf8")
    return dict(item, abc=plan["abc"], style=plan["style"])


def render(folder, item, cancel, update):
    free_chat_memory()
    folder.mkdir(parents=True, exist_ok=True)
    cli.save_json(folder / "input.json", item)
    if shutil.disk_usage(folder).free < 512 * 1024**2:
        raise ValueError("저장 공간이 부족해요. 512MB 이상 확보해 주세요.")
    raw = folder / "original.wav"
    temp = folder / "rendering.wav"
    scored = item.get("cot") == "full" and item["engine"] == "yue2"
    generate = not raw.exists()
    if generate:
        update("generating")
        if scored and (folder / "score.abc").exists():
            (folder / "score.abc").replace(folder / "previous.abc")
        directed = scored and item.get("performance") == performance.VERSION
        request = directed_input(folder,item,cancel) if directed else item
        run(command(request, temp), folder, cancel)
        if directed:
            (folder / "input.abc").replace(folder / "score.abc")
        update("checking")
    result = inspect(temp if generate else raw)
    if scored:
        result["score"] = score_info(folder)
        if (folder / "performance.json").is_file():
            plan = cli.read_json(folder / "performance.json")
            result["performance"] = dict(style=plan["style"],sections=[
                {k:s[k] for k in ("name","tags","actions","unmatched") if k in s}
                for s in plan["sections"]])
        if item.get("parentScoreHash") and result["score"]["sha256"] != item["parentScoreHash"]:
            raise ValueError("원곡의 ABC 악보가 변경되었어요.")
    if generate:
        temp.replace(raw)
    update("original", original=result)
    if not item["voice"]:
        return
    update("separating")
    if not (folder / "stems.json").exists():
        separate(raw,folder,cancel)
        cli.save_json(folder / "stems.json", {k: inspect(folder / (k + ".wav"))
                                             for k in ("vocals", "instrumental")})
    update("converting")
    cmd = [sys.executable, "-X", "utf8", str(ROOT / "studio/convert.py"), str(folder), item["voice"]]
    if item.get("ensemble"):
        run([sys.executable,"-X","utf8",str(ROOT / "studio/align_lyrics.py"),str(folder)],folder,cancel)
        cmd.append("--ensemble")
    if item.get("voiceProcessing") == ARTICULATION:
        cmd.append("--articulation")
        if item.get("backingMode") == "auto":
            cmd.append("--auto-backing")
        elif item.get("keepBacking"):
            cmd.append("--keep-backing")
    run(cmd, folder, cancel)
    update("checking")
    mix = inspect(temp)
    if item.get("ensemble"):
        mix["ensemble"] = cli.read_json(folder / "ensemble.json")
        for part in mix["ensemble"]["singers"]:
            part["sha256"] = cli.sha256(folder / part["file"])
    if item.get("backingMode") == "auto":
        mix["backing"] = cli.read_json(folder / "backing.json")
    if abs(mix["seconds"] - result["seconds"]) > .1:
        raise ValueError("변환본 길이가 원곡과 달라요.")
    temp.replace(folder / "mix.wav")
    update("converted", mix=mix)
