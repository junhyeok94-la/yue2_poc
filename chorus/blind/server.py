"""Local blind playback. Identity and source metadata stay off the public paths."""
from pathlib import Path
import json,sys
from http.server import ThreadingHTTPServer
from urllib.parse import urlsplit
from generate import OUT,ref

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'docs/v1-studio'))
from preview import Handler,FILES

LETTERS='ABCDEF'
FILES.clear()
FILES['/']=HERE/'index.html'
FILES['/app.js']=HERE/'app.js'
for letter in LETTERS:FILES['/'+letter+'.wav']=OUT/'listening'/(letter+'.wav')
def valid(votes):
    if not isinstance(votes,dict) or set(votes)!=set(LETTERS):return False
    return all(isinstance(row,list) and len(row)==4 and all(type(n) is int and 1<=n<=5 for n in row) for row in votes.values())

class Room(Handler):
    def response(self,obj,status=200):
        b=json.dumps(obj,ensure_ascii=False).encode('utf8')
        self.send_response(status)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Content-Length',str(len(b)))
        self.end_headers()
        self.wfile.write(b)
    def do_GET(self):
        if urlsplit(self.path).path=='/session':
            self.response({k:session[k] for k in ('id','target')}|{k:ref['input'][k] for k in ('style','lyrics')})
        else:super().do_GET()
    def do_POST(self):
        if self.path!='/reveal' or self.headers.get('Content-Type')!='application/json':
            self.send_error(404);return
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<4096:raise ValueError()
            body=json.loads(self.rfile.read(length))
            if not isinstance(body,dict) or body.get('id')!=session['id'] or not valid(body.get('votes')):raise ValueError()
        except (ValueError,TypeError):
            self.response({'error':'각 곡의 네 항목을 평가해 주세요.'},400);return
        result={key:{k:row[k] for k in ('family','seed','number','wall')} for key,row in zip(LETTERS,session['tracks'])}
        self.response(result)
if __name__=='__main__':
    session=json.loads((OUT/'private-key.json').read_text('utf8'))
    assert len(session['tracks'])==6 and all(f.is_file() for f in FILES.values())
    address=('127.0.0.1',17886)
    url='http://%s:%s/' % address
    if '--open' in sys.argv:
        import webbrowser
        from http.client import HTTPConnection
        client=HTTPConnection(*address,timeout=2)
        try:
            client.request('GET','/session')
            if json.loads(client.getresponse().read(16384)).get('id')==session['id']:
                webbrowser.open(url)
                sys.exit(0)
        except (OSError,ValueError,AttributeError):
            pass
        finally:
            client.close()
    with ThreadingHTTPServer(address,Room) as server:
        print(url,flush=True)
        if '--open' in sys.argv:webbrowser.open(url)
        server.serve_forever()

