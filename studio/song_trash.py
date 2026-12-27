"""Song retention and retryable cleanup of files owned by deleted projects."""
import json
import re
import shutil
import time
import traceback

DAYS = 30
INTERVAL = 3600
TAKE = re.compile(r"[a-f0-9]{32}")
ASSET = re.compile(r"[a-f0-9]{32}\.(?:webm|ogg|mp3|wav|m4a|flac)")


def setup(db):
    db.execute("CREATE TABLE IF NOT EXISTS trash_files(name TEXT PRIMARY KEY)")


def attachments(body):
    for message in body.get("messages", []):
        if isinstance(message, dict):
            name = message.get("asset")
            if isinstance(name, str) and ASSET.fullmatch(name):
                yield name


def candidates(db, expired=False):
    cutoff = time.time() - DAYS * 86400
    songs = {}
    for row in db.execute("""SELECT id,rev,json_extract(body,'$.trashedAt') AS removed FROM docs
                             WHERE kind='song' AND json_extract(body,'$.hidden')=1"""):
        if not expired or (isinstance(row["removed"], (int, float)) and 0 < row["removed"] <= cutoff):
            songs[row["id"]] = row["rev"]
    return songs


def remove(db, ident):
    # The caller holds the write transaction and checked the song revision and hidden state.
    names = {r["id"] for r in db.execute("SELECT id FROM takes WHERE song=?", (ident,))}
    for row in db.execute("SELECT body FROM docs WHERE id=? UNION ALL SELECT body FROM history WHERE id=?",
                          (ident, ident)):
        names.update(attachments(json.loads(row["body"])))
    db.executemany("INSERT OR IGNORE INTO trash_files(name) VALUES (?)", ((name,) for name in names))
    db.execute("DELETE FROM history WHERE id=?", (ident,))
    db.execute("DELETE FROM takes WHERE song=?", (ident,))
    db.execute("DELETE FROM docs WHERE id=?", (ident,))


def cleanup(app):
    # Only run after the deletion transaction has committed. A crashed process or a
    # locked media file leaves a durable entry for the next sweep.
    with app.db() as db:
        entries = [r[0] for r in db.execute("SELECT name FROM trash_files")]
        for name in entries:
            try:
                if TAKE.fullmatch(name):
                    path = app.home / name
                    if db.execute("SELECT 1 FROM takes WHERE id=?", (name,)).fetchone():
                        continue
                    # Revoicing jobs may have been queued before the parent went to trash.
                    children = db.execute("SELECT id FROM takes WHERE json_extract(input,'$.parent')=?",
                                          (name + "/original",))
                    if any(not (app.home / child[0] / "original.wav").is_file() for child in children):
                        continue
                    if db.execute("""SELECT 1 FROM vocal_sources WHERE kind='song' AND ref IN (?,?)
                                     AND stage IN ('queued','decode','separate','analyze')""",
                                  (name + "/original", name + "/mix")).fetchone():
                        continue
                    if path.exists():
                        if path.is_symlink() or path.resolve() != path:
                            continue
                        shutil.rmtree(path)
                elif ASSET.fullmatch(name):
                    path = app.home / "assets" / name
                    if db.execute("""SELECT 1 FROM docs WHERE instr(body,?)
                                     UNION ALL SELECT 1 FROM history WHERE instr(body,?)
                                     UNION ALL SELECT 1 FROM voice_jobs WHERE instr(inputs,?) LIMIT 1""",
                                  (name, name, name)).fetchone():
                        continue
                    if path.is_symlink() or path.resolve() != path:
                        continue
                    path.unlink(missing_ok=True)
                else:
                    continue
                db.execute("DELETE FROM trash_files WHERE name=?", (name,))
            except OSError:
                traceback.print_exc()
        return db.execute("SELECT count(*) FROM trash_files").fetchone()[0]
