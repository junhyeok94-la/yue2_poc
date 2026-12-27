"""Opt-in real Ollama replay. Read original revision history without writing to the user's DB."""
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import threading
import time
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"studio"))
import director
from store import Studio, uid
from server import Handler, StudioHTTPServer


def fixture():
    with sqlite3.connect((ROOT/"outputs/studio-v1/studio.sqlite").as_uri()+"?mode=ro",uri=True) as db:
        key,body=db.execute("SELECT id,body FROM docs WHERE kind='song' AND json_extract(body,'$.title')='Momentom'").fetchone()
        history=[json.loads(row[0]) for row in db.execute("SELECT body FROM history WHERE id=? ORDER BY rev",(key,))]
    original=json.loads(body)["messages"][:10]
    user=[m["text"] for m in original if m["role"]=="user"]
    assistant=[m for m in original if m["role"]=="assistant"]
    assert len(user)==len(assistant)==4
    seed=history[0]
    assert seed["lyrics"]==assistant[0]["base"]
    assert history[1]["lyrics"]==seed["lyrics"]+"\n\n"+assistant[1]["lyrics"]
    seed.update(messages=[],input="",mode="talk",idx=-1,chosen="",stars=[],marks=[])
    return seed, user, assistant, history[1]


def main():
    seed,turns,assistant,control=fixture()
    run=ROOT/"outputs/v1-check"/("momentom-"+uid())
    run.mkdir(parents=True)
    print(run,flush=True)
    with tempfile.TemporaryDirectory(dir=run) as tmp, StudioHTTPServer(("127.0.0.1",0),Handler) as http:
        app=http.app=Studio(tmp)
        http.origin=f"http://127.0.0.1:{http.server_port}"
        with app.db() as db:
            app.save(db,uid(),"song",0,seed)
        thread=threading.Thread(target=http.serve_forever,daemon=True)
        thread.start()
        try:
            subprocess.run(["node","tests/replay_momentom.cjs",http.origin,str(run)],
                           input=json.dumps(turns).encode(),check=True,cwd=ROOT,timeout=800)
        finally:
            http.shutdown()
        replay=next(d["body"] for d in app.state()["docs"] if d["kind"]=="song")
        assert [m["text"] for m in replay["messages"] if m["role"]=="user"]==turns
        assert not app.state()["takes"]
    # The alternative first two answers change the resulting draft. Verify the original draft separately.
    control["messages"]=control["messages"][:7]+[{"role":"user","text":turns[3]}]
    control["messages"][-2]=dict(control["messages"][-2],plan=dict(part="Bridge",after=3,
        brief="두 번째 후렴 직전에 시점이 바뀌는 새 가사와 악기 변화를 제안해 주세요."),base=control["lyrics"])
    probe=director.chat(control)
    assert probe["mode"]=="insert" and len(probe["changes"])==1
    change=probe["changes"][0]
    assert change["start"]==change["end"]
    lines=control["lyrics"].split("\n")
    final=lines[:change["start"]]+change["after"].split("\n")+lines[change["start"]:]
    report=dict(initial=seed["lyrics"],turns=turns,old=assistant,new=replay,
                control={"base":control["lyrics"],"new":"\n".join(final),"change":change})
    (run/"replay.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    print("PASS 4 original messages, separate control, no music job",flush=True)


if __name__=="__main__":
    main()
