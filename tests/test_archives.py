"""Backup lifecycle in private, disposable workspaces."""
from pathlib import Path
import json
import sys
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"studio"))
import archives
from store import uid, Studio


class ArchivesTest(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base=Path(temp.name).resolve()
        mock=patch("store.voice_models",return_value={})
        mock.start()
        self.addCleanup(mock.stop)
        self.app=Studio(self.base/"studio-v1")
        self.addCleanup(self.app.close)
        self.out=self.base/"studio-backups"
        self.copies=self.base/"studio-copies"
        self.song=uid()
        self.body=dict(title="눈",voice="",lyrics="오늘",engine="yue2",style="indie")
        with self.app.db() as db:
            self.app.save(db,self.song,"song",0,self.body)
        for name in ("studio-v1/assets/memo.wav","voice-test/duet/guest-bank.pt",
                     "voice-test/casting/runs/a/rain-320.pth","vocal-import/source/take.wav"):
            path=self.base/name
            path.parent.mkdir(exist_ok=True,parents=True)
            path.write_bytes(name.encode())

    def create(self):
        entry=archives.snapshot(self.app,self.out,{})
        return self.out/(entry["key"]+".zip")

    def test_restore_isolated_snapshot_and_recover_old_trash(self):
        self.app.trash_song(self.song,1,False,{})
        with self.app.db() as db:
            db.execute("UPDATE docs SET body=json_set(body,'$.trashedAt',1) WHERE id=?",(self.song,))
        source=self.create()
        before=(self.app.home/"studio.sqlite").read_bytes()
        key=archives.restore(source,self.copies,{})
        base=self.copies/key
        restored=Studio(base/"studio-v1")
        self.addCleanup(restored.close)
        self.assertEqual((base/"vocal-import/source/take.wav").read_bytes(),b"vocal-import/source/take.wav")
        self.assertEqual((base/"voice-test/duet/guest-bank.pt").read_bytes(),b"voice-test/duet/guest-bank.pt")
        self.assertFalse((base/"studio-backups").exists())
        restored.trash_song(self.song,2,True,{})
        self.assertFalse(restored.state()["docs"][0]["body"].get("hidden"))
        self.assertEqual(before,(self.app.home/"studio.sqlite").read_bytes())

    def test_hash_error_and_escape_are_never_published(self):
        source=self.create()
        for error in ("corrupt","escape"):
            bad=self.out/(error+".zip")
            with ZipFile(source) as src, ZipFile(bad,"w") as out:
                manifest=json.loads(src.read("manifest.json"))
                for name in manifest["files"]:
                    out.writestr(name,b"bad" if name.endswith("memo.wav") else src.read(name))
                if error=="escape":
                    name="studio-v1/../../escape"
                    manifest["files"][name]=""
                    out.writestr(name,b"bad")
                out.writestr("manifest.json",json.dumps(manifest))
            with self.assertRaises(ValueError):
                archives.restore(bad,self.copies,{})
            self.assertEqual(list(self.copies.iterdir()),[])

    def test_no_partial_snapshot_or_queued_backup(self):
        self.app.queue(self.song,1,uid())
        with self.assertRaises(ValueError):
            self.create()
        self.assertFalse(self.out.exists())

    def test_separate_workspaces_stale_writes_and_auto_policy(self):
        self.app.close()
        holder=SimpleNamespace()
        mgr=archives.Manager(holder,self.base,lambda _:None)
        self.addCleanup(mgr.close)
        with mgr.writing("main"):
            with self.assertRaises(ValueError):mgr.command(dict(action="create"),"main")
        def run(action,**kw):
            mgr.command(dict(action=action,**kw),mgr.active)
            mgr.thread.join(20)
            self.assertFalse(mgr.job["running"])
            self.assertNotIn("error",mgr.job)
        run("automatic")
        with patch("archives.time.time",return_value=time.time()+86500):
            run("automatic")
        self.assertEqual(len(mgr.entries()),1)
        run("restore",key=mgr.entries()[0]["key"])
        key=mgr.job["copy"]
        mgr.command(dict(action="open",key=key),"main")
        with self.assertRaises(ValueError):
            with mgr.writing("main"):pass
        with holder.app.db() as db:
            holder.app.save(db,self.song,"song",1,dict(self.body,title="다른 눈"))
        mgr.command(dict(action="open",key="main"),key)
        self.assertEqual(holder.app.state()["docs"][0]["body"]["title"],"눈")
