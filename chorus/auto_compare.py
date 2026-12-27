"""Rebuild automatic auditions from raw.wav + lyrics only. Run at project root."""
from pathlib import Path
import sys, json, subprocess, io, base64
from urllib.request import Request, urlopen
import soundfile as sf
import numpy as np
from scipy.signal import resample_poly
from voice import segment

D=Path('outputs/auto-chorus')
D.mkdir(exist_ok=True)
source=Path('outputs/chorus-compare/raw.wav')
lyrics='나는 괜찮아\n이제는\n너 없이도 잘 지내\n정말'
text='[Chorus]\n'+lyrics
style='Korean, contemporary R&B pop, intimate clear female lead, solo a cappella, dry vocal, expressive syncopated phrasing'
cli='runtime/audio.cpp-v0.8.1/audiocpp_cli.exe'

def run(name,cmd):
    log=D/(name+'.log')
    with log.open('w') as f:
        subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,timeout=600,check=True)
    print(name,'done',flush=True)

def extract():
    from voice import WEIGHTS
    from infer.rmvpe import RMVPE
    x,h=sf.read(source,dtype='float32')
    assert h==16000 and x.ndim==1
    x=x[:len(x)//160*160]
    f=RMVPE(str(WEIGHTS/'rmvpe.pt'),False,'cuda:0').infer_from_audio(np.pad(x*.9/max(abs(x)),8000,mode='reflect'),thred=.03)[50:50+len(x)//160]
    np.save(D/'f0.npy',f)
    notes=segment(f,np.sqrt((x.reshape(-1,160)**2).mean(1)))
    (D/'notes.json').write_text(json.dumps(notes))
    (D/'lyrics.txt').write_text(lyrics,encoding='utf8')
    # Fit a sixteenth-note clock to detected onsets, with a weak central tempo prior.
    starts=np.array([a for a,b,m in notes])
    def loss(bpm):
        z=starts*bpm/1500
        return np.mean(abs(z-z.round()))+.04*((bpm-100)/40)**2
    bpm=min(range(70,141),key=loss)
    beat=1500/bpm
    slots=[None]*int(np.ceil(len(f)/beat))
    for a,b,m in notes:
        for j in range(round(a/beat),round(b/beat)):
            slots[j]=m
    slots.extend([None]*(-len(slots)%16))
    def token(m):
        if m is None:return 'z'
        p='C ^C D ^D E F ^F G ^G A ^A B'.split()[m%12]
        if m>=72:return p.lower()+"'"*((m-72)//12)
        return p+','*max(0,(71-m)//12)
    import itertools
    bars=[]
    for i in range(0,len(slots),16):
        tokens=[]
        for m,g in itertools.groupby(slots[i:i+16]):
            length=len(list(g))
            tokens.append(token(m)+(str(length) if length>1 else ''))
        bars.append(' '.join(tokens))
    abc=f'X:1\nT:Chorus\nM:4/4\nL:1/16\nQ:1/4={bpm}\nV: Vocal clef=treble name="Vocal Melody" snm="Vocal"\nK:C\n% chorus\nV: Vocal\n'+' | '.join(bars)+' |]\n'
    (D/'input.abc').write_text(abc)
    print(abc)

def yue():
    sys.path.insert(0,'src')
    from music_studio.cli import build_command,read_json
    cmd=build_command(read_json('config/local.json'),dict(lyrics=text,style=style,cot='melody',abc=True,steps=8,seed=42,threads=6),D/'yue.wav')
    run('yue',cmd)

def ace():
    run('ace',[cli,'--task','gen','--family','ace_step','--model','models/ace-step-1.5-turbo-q8_0.gguf','--backend','cuda','--task-route','cover','--audio',str(source),'--text',style,'--lyrics',text,'--request-option','language=ko','--seed','42','--out',str(D/'ace.wav'),'--log'])

if __name__=='__main__':
    for action in sys.argv[1:]:
        {'extract':extract,'yue':yue,'ace':ace}[action]()

