from auto_compare import D,lyrics
import sys,json,re
from pathlib import Path
import numpy as np
sys.path[:0]=['runtime/ds-lib','runtime/scylla/runtime']
from scyllasband.cli import main

bpm=int(re.search('Q:1/4=(\\d+)',(D/'input.abc').read_text())[1])
aligned=iter(json.loads((D/'alignment.json').read_text('utf8')))
pitch=np.load(D/'f0.npy')
notes=[]
end=0
for word in lyrics.split():
    parts=[]
    for char in word:
        _,a,b=next(aligned)
        if a>end:
            notes.append(['-','rest',(a-end)*bpm/6000])
        pitches=pitch[a:b]
        midi=round(69+12*np.log2(np.median(pitches[pitches>0])/440))
        key='C C# D D# E F F# G G# A A# B'.split()[midi%12]+str(midi//12-1)
        parts.append([key,(b-a)*bpm/6000])
        end=b
    for n,part in enumerate(parts,1):
        notes.append([word+'~'+str(n) if len(parts)>1 else word,*part])
score=dict(text=lyrics,bpm=bpm,style='pop',notes=notes)
path=D/'scylla.json'
path.write_text(json.dumps(score,ensure_ascii=False),encoding='utf8')
sys.argv=['scyllasband','sing','--score',str(path),'--engine','python','--bundle','runtime/scylla/onnx','--backend','onnx','--language','ko','--seed','42','--no-register','-o',str(D/'scylla.wav')]
sys.exit(main())

