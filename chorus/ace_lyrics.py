"""Zero hand-alignment ACE-Step trials on the original chorus."""
import sys, json, subprocess, base64
from urllib.request import Request, urlopen
from auto_compare import D,lyrics,style,cli
from pathlib import Path
OUT=Path('outputs/ace-lyrics')
OUT.mkdir(exist_ok=True)
tests={
    'soft':(D/'raw.wav',0.75),
    'chiaki':(D/'chiaki.wav',1.0),
    'guide':(OUT/'pronunciation.wav',1.0),
    'tiger':(D/'tiger.wav',1.0),
    'detail':(OUT/'pronunciation.wav',1.0),
    'plain':(D/'raw.wav',1.0),
    'clarity':(OUT/'pronunciation.wav',1.0),
    'lyric':(D/'tiger.wav',1.0),
    'clear':(D/'tiger.wav',0.875),
    'retry':(OUT/'pronunciation.wav',1.0),
    'lead':(OUT/'pronunciation.wav',1.0),
    'lead2':(D/'tiger.wav',1.0),
}
def synth(name):
    src,strength=tests[name]
    if name=='guide':
        payload=dict(text=lyrics,wav=base64.b64encode((D/'raw.wav').read_bytes()).decode())
        req=Request('http://127.0.0.1:7881/audio',json.dumps(payload).encode(),{'Content-Type':'application/json'})
        with urlopen(req,timeout=150) as response:
            src.write_bytes(base64.b64decode(json.load(response)['wav']))
    cmd=[cli,'--task','gen','--family','ace_step','--model','models/ace-step-1.5-turbo-q8_0.gguf',
         '--backend','cuda','--session-option','ace_step.mem_saver=true','--task-route','cover',
         '--audio',str(src),'--text',style,'--lyrics','[Chorus]\n'+lyrics,'--language','ko',
         '--seed','42','--request-option',f'audio_cover_strength={strength}',
         '--out',str(OUT/(name+'.wav')),'--log']
    if name=='detail':
        cmd[cmd.index('cover')]='cover-nofsq'
    if name in ('plain','clarity','lyric','clear','retry'):
        cmd[cmd.index('--text')+1]='Korean K-pop R&B chorus, clearly enunciated Korean lyrics, expressive female lead singing the words from the first beat, dry solo vocal'
        cmd[cmd.index('--lyrics')+1]=lyrics
        cmd[cmd.index('--seed')+1]='1234' if name not in ('clear','retry') else '2026'
    if name in ('lead','lead2'):
        # Give the opening words musical context using an automatic pre-roll.
        import soundfile as sf
        import numpy as np
        x,h=sf.read(src)
        a,b=json.loads((D/'alignment.json').read_text())[-2:]
        start=round(a[1]*h/100)
        prefix=x[start:]
        prepared=OUT/(name+'-input.wav')
        sf.write(prepared,np.concatenate([prefix,x]),h)
        cmd[cmd.index('--audio')+1]=str(prepared)
        cmd[cmd.index('--lyrics')+1]='[Verse]\n'+lyrics.splitlines()[-1]+'\n[Chorus]\n'+lyrics
        cmd[cmd.index('--out')+1]=str(OUT/(name+'-full.wav'))
    with (OUT/(name+'.log')).open('w') as log:
        subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=700)
    if name in ('lead','lead2'):
        y,r=sf.read(OUT/(name+'-full.wav'))
        j=round(len(prefix)*r/h)
        sf.write(OUT/(name+'.wav'),y[j:j+round(len(x)*r/h)],r)
    print(name,'done',flush=True)
if __name__=='__main__':
    for name in sys.argv[1:]:
        synth(name)
