"""Render the 11.4 s December comparison from the project root, server running."""
from pathlib import Path
import io,json,base64,urllib.request as u
import numpy as np,soundfile as sf
folder=Path('outputs/chorus-compare')
folder.mkdir(exist_ok=True)
wav=(folder/'raw.wav').read_bytes()
def api(x,text=''):
 req=u.Request('http://127.0.0.1:7881/audio',json.dumps(dict(wav=base64.b64encode(x).decode(),text=text)).encode(),{'Content-Type':'application/json'})
 d=json.load(u.urlopen(req,timeout=150))
 return d['notes'],base64.b64decode(d['wav'])
import sys
sys.path.insert(0,'chorus')
from voice import WEIGHTS
from infer.rmvpe import RMVPE
x=sf.read(folder/'raw.wav',dtype='float32')[0]
x=np.pad(x*.9/abs(x).max(),8000,mode='reflect')
f=RMVPE(str(WEIGHTS/'rmvpe.pt'),False,'cuda:0').infer_from_audio(x,thred=.03)[50:1190]
np.save(folder/'pitch.npy',f)
_,direct=api(wav)
(folder/'direct.wav').write_bytes(direct)
n,y=api(wav,'나는 괜찮아\n이제는\n너 없이도 잘 지내\n정말')
(folder/'a.wav').write_bytes(y)
(folder/'notes.json').write_text(json.dumps(n))



import sys,re
sys.path.insert(0,'runtime/ds-lib')
import onnxruntime as ort
from scipy.ndimage import gaussian_filter1d
from scipy.signal import resample_poly
base=Path('models/tiger')
opt=ort.SessionOptions()
opt.intra_op_num_threads=4
opt.graph_optimization_level=ort.GraphOptimizationLevel.ORT_DISABLE_ALL
ort.set_seed(42)
def net(path):
 return ort.InferenceSession(str(base/path),opt,providers=['CPUExecutionProvider'])
phones=(base/'dsacoustic/phonemes.txt').read_text().splitlines()
mapping=dict(re.findall(r'grapheme: ([가-힣])\s+phonemes: \[([^\]]+)\]',(base/'dsdur/dsdict.yaml').read_text('utf8')))
f=np.load(folder/'pitch.npy')
frame=lambda cs:round(cs*.01*44100/512)
N=frame(len(f))
idx=np.where(f>0)[0]
curve=gaussian_filter1d(np.interp(np.arange(N)*51200/44100,idx,f[idx]),1.6)
seq=[];dur=[]
def push(phone,d):
 seq.append(phones.index(phone))
 dur.append(d)
vowels='a oo ee eo ux iy'.split()
for syll,bounds in [('나는괜차나',[87,126,200,228,267,365]),('이제는',[393,430,473,564]),('너업씨도잘지내',[621,665,709,738,797,835,908,1008]),('정말',[1043,1087,1140])]:
 push('SP',frame(bounds[0])-sum(dur))
 for ch,end in zip(syll,bounds[1:]):
  parts=mapping[ch].split(', ')
  lengths=[0 if p in vowels else (9 if p in ['ch','sh','c'] else 4 if p in ['w','pq'] else 6) for p in parts]
  lengths[lengths.index(0)]=frame(end)-sum(dur)-sum(lengths)
  for p,d in zip(parts,lengths):push(p,d)
assert min(dur)>0 and sum(dur)==N
emb=np.fromfile(base/'dsacoustic/tiger_fresh.emb',dtype='float32')
f0=curve[None].astype('float32')
inputs=dict(tokens=np.array([seq],dtype='int64'),durations=np.array([dur],dtype='int64'),f0=f0,gender=np.zeros_like(f0),velocity=np.ones_like(f0),spk_embed=np.tile(emb,(1,N,1)),depth=np.array(.55,dtype='float32'),steps=np.array(24,dtype='int64'))
print('render',N)
mel=net('dsacoustic/acoustic.onnx').run(None,inputs)[0]
print(mel.shape,mel.min(),mel.max())
y=net('dsvocoder/tgm_hifigan.onnx').run(None,dict(mel=mel,f0=f0))[0].flatten()
print(len(y),abs(y).max())
y=y*.9/max(abs(y))
sf.write(folder/'b.wav',y,44100)
b=io.BytesIO()
sf.write(b,resample_poly(y,160,441),16000,format='WAV')
_,z=api(b.getvalue())
(folder/'c.wav').write_bytes(z)



import runpy
runpy.run_path('chorus/phrase_take.py', run_name='__main__')
runpy.run_path('chorus/make_player.py', run_name='__main__')
