"""Serve only the v1 prototype and the local recordings shown in it."""
import json
import re
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FILES = {"/" + name: HERE / name for name in (
    "index.html", "studio.css", "studio.js", "media.js", "library.css", "library.js",
    "production.js", "production.css"
)}
FILES["/"] = HERE / "index.html"

def register_audio(relative):
    path = (ROOT / relative).resolve()
    if path.is_relative_to(ROOT / "outputs") and path.suffix == ".wav":
        FILES["/" + relative] = path

for name in re.findall(r'"file":"\.\./\.\./(outputs/[^"]+\.wav)"', (HERE / "studio.js").read_text("utf8")):
    register_audio(name)
base = "outputs/voice-test/casting/"
register_audio(base + "reference.wav")
clips = (HERE / "media.js").read_text("utf8").splitlines()[0]
for _, clip, *_ in json.loads(clips.split("=", 1)[1].rstrip(";")):
    register_audio(base + clip.split("_")[0] + "/" + clip + ".wav")

class Handler(SimpleHTTPRequestHandler):
    def send_head(self):
        path = FILES.get(urlsplit(self.path).path)
        if not path or not path.is_file():
            self.send_error(404)
            return None
        # Chromium seeks by byte range, including when jumping to a track's outro.
        self.remaining = None
        if path.suffix != ".wav":
            return super().send_head()
        size = path.stat().st_size
        start, end = 0, size - 1
        requested = re.fullmatch(r"bytes=(\d{0,18})-(\d{0,18})", self.headers.get("Range", ""))
        if requested and any(requested.groups()):
            left, right = requested.groups()
            if left:
                start = int(left)
                if right:
                    end = min(end, int(right))
            else:
                start = max(0, size - int(right))
            if start > end:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return None
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(200)
        self.remaining = end - start + 1
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(self.remaining))
        self.end_headers()
        audio = path.open("rb")
        audio.seek(start)
        return audio

    def copyfile(self, source, outputfile):
        if self.remaining is None:
            return super().copyfile(source, outputfile)
        try:
            while self.remaining:
                data = source.read(min(self.remaining, 65536))
                if not data:
                    break
                outputfile.write(data)
                self.remaining -= len(data)
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
            pass  # A seek cancels the previous stream.

    def translate_path(self, path):
        return str(FILES[urlsplit(path).path])

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 17884), Handler) as server:
        print("http://127.0.0.1:17884/")
        server.serve_forever()
