"""Smoke-test all audio URLs, blind session boundaries and scoring without showing any answers."""
from http.client import HTTPConnection
from pathlib import Path
import json, wave
import numpy as np
import soundfile as sf
from generate import OUT
def exchange(method,path,payload=None,extra=None):
    client=HTTPConnection('127.0.0.1',17886,timeout=12)
    client.request(method,path,body=None if payload is None else json.dumps(payload),
                   headers={'Content-Type':'application/json',**(extra or {})})
    res=client.getresponse()
    data=res.read()
    client.close()
    return res.status,data
code,payload=exchange('GET','/session')
session=json.loads(payload)
assert code==200 and set(session)=={'id','target','style','lyrics'}
for path in ('/private-key.json','/record.json','/../private-key.json','/yue2/1/audio.wav'):
    assert exchange('GET',path)[0]==404
assert exchange('POST','/reveal',{'id':session['id'],'votes':{}})[0]==400
scores={k:[3]*4 for k in 'ABCDEF'}
code,body=exchange('POST','/reveal',{'id':session['id'],'votes':scores})
result=json.loads(body)
assert code==200 and set(result)==set(scores)
assert sorted(t['family'] for t in result.values())==['minimax']*3+['yue2']*3
active=0
for letter,row in result.items():
    file=OUT/'listening'/(letter+'.wav')
    with wave.open(str(file)) as wav:
        assert wav.getnchannels()==2 and wav.getframerate()==44100 and wav.getsampwidth()==2
        assert wav.getnframes()>5*44100
    with file.open('rb') as f:
        f.seek(32768)
        assert exchange('GET','/'+file.name,extra={'Range':'bytes=32768-33791'})==(206,f.read(1024))
    y,h=sf.read(file,dtype='float32')
    assert np.isfinite(y).all() and np.std(y)>.001
    origin=OUT/row['family']/str(row['number'])/'audio.wav'
    assert abs(sf.info(origin).duration-len(y)/h)<.002
    with sf.SoundFile(origin) as src:
        blocks=src.blocks(blocksize=10*src.samplerate,dtype='float32')
        active+=int(all(np.max(np.abs(x))>.01 for x in blocks if len(x)>=2*src.samplerate))
print('PASS: six full WAVs, ranges, identity isolation, validated rating gate, 3 + 3 answers')
print('Originals with signal in every 10s block (ignoring tails shorter than 2s):',active,'/ 6')
