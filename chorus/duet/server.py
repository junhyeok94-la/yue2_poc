"""Local A/B room. Share the v1 player's HTTP byte-range implementation."""
from pathlib import Path
from http.server import ThreadingHTTPServer
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'docs/v1-studio'))
from preview import Handler,FILES

FILES.clear()
FILES['/']=HERE/'index.html'
for f in (ROOT/'outputs/voice-test/duet/listen').glob('*.wav'):
    FILES['/'+f.name]=f
if __name__=='__main__':
    with ThreadingHTTPServer(('127.0.0.1',17885),Handler) as server:
        print('http://127.0.0.1:17885/',flush=True)
        server.serve_forever()
