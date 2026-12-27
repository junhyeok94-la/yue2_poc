"""Opt-in GPU integration run. Uses its own database and never edits the library."""
from pathlib import Path
import sys
import threading
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studio"))
from store import Studio, ROOT, previous, uid

home = ROOT / "outputs/v1-check" / uid()
print(home)
app = Studio(home)
song = uid()
draft = previous()["220859-4c201d1a"][1]
with app.db() as db:
    app.save(db, song, "song", 0, draft)
with patch("store.secrets.randbelow", side_effect=[20260923,873241]):
    a = app.queue(song, 1, uid())
    b = app.queue(song, 1, uid(), repeat=a)
draft["lyrics"] += "\n테스트 중 수정"
with app.db() as db:
    app.save(db,song,"song",1,draft)
app.task.start()
last = None
while True:
    rows = app.state(True)["takes"]
    states = [t["status"] for t in rows]
    if states != last:
        print(states)
        last = states
    if states == ["done","done"]:
        break
    assert "failed" not in states, rows
    time.sleep(1)
app.close()
draft.update(chosen=a+"/original",stars=[b+"/original"])
with app.db() as db:
    app.save(db,song,"song",2,draft)
loaded = Studio(home).state()
assert next(d for d in loaded["docs"] if d["id"]==song)["body"] == draft
assert len({t["output"]["original"]["sha256"] for t in rows})==2
assert all(t["input"]["lyrics"] != draft["lyrics"] for t in rows)
print("PASS two independent GPU renders, immutable inputs, chosen and star after reopen")
