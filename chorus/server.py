"""Run with runtime/voice-env/Scripts/python.exe chorus/server.py"""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import base64
import io
import json
import logging
import threading
from urllib.request import urlopen,Request

from voice import ROOT,Voice,sf

HOST='127.0.0.1:7881'
LOCK=threading.Lock()
engine=None
SYSTEM="""너는 한국어로 디렉터와 함께 후렴을 쓰는 가수 서윤이다. 한국어 존댓말로 짧게 대화한다.
현재 후렴, 음표 [시작,끝(10ms 단위),MIDI], 지시 대상과 디렉을 읽어라. 실제로 노래를 불렀다고 말하지 마라.
감정·리듬만 묻거나 허밍만 주면 가사는 만들지 않는다. 작사 요청이면 구체적인 장면과 입말로 부르기 쉬운 한국어 후렴을 쓴다.
음표가 있으면 음표 수와 한글 음절 수를 맞추고 긴 쉼에서 줄을 나눈다. 사용자가 쓴 가사는 우선 보존한다.
대상 행이 있으면 그 행만 다룬다. 가사 수정 요청이 없으면 가사는 그대로 둔다. 음표나 오디오 편집을 완료했다고 하지 마라.
reply는 구체적인 창작 제안이나 질문 한 문장 (알겠습니다, 쓰겠습니다 등 형식적 대답 금지), mood는 곡의 감정 한 줄, lyrics는 제안할 가사만 줄바꿈으로 구분한 문자열이다.
행 수정 때는 해당 한 줄만 lyrics에 쓴다. 가사 제안이 필요 없으면 lyrics는 빈 문자열이다."""
SCHEMA={'type':'object','properties':{k:{'type':'string'} for k in ('reply','mood','lyrics')},
        'required':['reply','mood','lyrics']}


def chat(data):
    context={k:data.get(k) for k in ('notes','lyrics','target','mood','directions')}
    messages=[{'role':'system','content':SYSTEM}]
    for m in data['history'][-10:]:
        if m['role'] in ('user','assistant'):
            messages.append({'role':m['role'],'content':str(m['content'])[:1000]})
    messages.append({'role':'user','content':json.dumps(context,ensure_ascii=False)+'\n'+data['message']})
    body={'model':'qwen3:8b','think':False,'stream':False,'format':SCHEMA,'messages':messages,
          'options':{'num_gpu':30,'num_ctx':4096,'num_predict':650,'temperature':.55}}
    req=Request('http://127.0.0.1:11434/api/chat',json.dumps(body).encode(),{'Content-Type':'application/json'})
    with urlopen(req,timeout=140) as res:
        return json.loads(json.load(res)['message']['content'])


def audio(data):
    global engine
    with sf.SoundFile(io.BytesIO(base64.b64decode(data['wav'],validate=True))) as src:
        if src.samplerate!=16000 or src.channels!=1 or not 8000<=len(src)<=480000 or src.format!='WAV':
            raise ValueError('0.5초~30초 녹음만 사용할 수 있습니다.')
        x=src.read(dtype='float32')
    if engine is None:
        engine=Voice()
    notes,y=engine.render(x,data.get('text',''))
    engine.t.cuda.empty_cache()
    buf=io.BytesIO()
    sf.write(buf,y,40000,format='WAV')
    return dict(notes=notes,wav=base64.b64encode(buf.getvalue()).decode())


class Handler(BaseHTTPRequestHandler):
    def send(self,status,payload,mime='application/json'):
        if isinstance(payload,dict):
            payload=json.dumps(payload).encode()
        self.send_response(status)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(payload)))
        self.send_header('Cache-Control','no-store')
        self.send_header('Permissions-Policy','microphone=(self)')
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if self.headers.get('Host')!=HOST or self.path!='/':
            return self.send_error(404)
        self.send(200,(ROOT/'chorus/index.html').read_bytes(),'text/html; charset=UTF-8')

    def do_POST(self):
        if (self.headers.get('Host')!=HOST or self.headers.get('Origin','http://'+HOST)!='http://'+HOST
            or self.headers.get_content_type()!='application/json' or self.path not in ('/chat','/audio')):
            return self.send_error(403)
        length=int(self.headers.get('Content-Length',0))
        if not 0<length<1600000:
            return self.send_error(413)
        try:
            data=json.loads(self.rfile.read(length))
            with LOCK:
                result=chat(data) if self.path=='/chat' else audio(data)
            self.send(200,result)
        except Exception as exc:
            logging.exception('request failed')
            msg='Ollama 응답을 확인해주세요.' if self.path=='/chat' else '오디오 처리 실패 · 서버 로그를 확인하세요.'
            self.send(422,dict(error=str(exc) if isinstance(exc,ValueError) else msg))


if __name__=='__main__':
    ThreadingHTTPServer(('127.0.0.1',7881),Handler).serve_forever()

