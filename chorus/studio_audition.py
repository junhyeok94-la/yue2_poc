"""Local auditions. Run from project root with runtime/voice-env/Scripts/python."""
from pathlib import Path
import subprocess, sys, json
import numpy as np
import soundfile as sf
from scipy.ndimage import gaussian_filter1d, median_filter
from auto_compare import D, source, lyrics, cli

out = D / 'studio'
out.mkdir(exist_ok=True)
model = Path('models/ace-step-1.5-base-bf16.gguf')

def score():
    from auto_svs import align, reading
    x, rate = sf.read(source)
    assert rate == 16000
    f = np.load(D/'f0.npy')
    x = x[:len(f)*160]
    energy = np.mean(x.reshape(-1,160)**2,axis=1)**.5
    # Discard quiet pitch detections in breaths, then align all lines afresh.
    f[gaussian_filter1d(energy, 1.5) < .045*max(energy)] = 0
    v = np.flatnonzero(f)
    pitch = np.interp(np.arange(len(f)),v,69+12*np.log2(f[v]/440))
    pitch = gaussian_filter1d(median_filter(pitch,11),3)
    lines = [reading(line) for line in lyrics.splitlines()]
    segments = align(f,x,lines)
    events = []
    for syllable, a, b in segments:
        # Weighted median avoids using low-energy pitch slides for note centers.
        order = np.argsort(pitch[a:b])
        w = np.cumsum(energy[a:b][order])
        key = int(round(pitch[a+order[np.searchsorted(w,w[-1]*.5)]]))
        events.append([syllable,int(a),int(b),key])
    assert len(events)==len(''.join(lines))
    (out/'score.json').write_text(json.dumps(events,ensure_ascii=False),'utf8')
    return events, pitch, f

def cover(name, ref, seed, strength, cfg, route='cover', repeat=1):
    assert model.stat().st_size == 10090405184
    words = lyrics
    if name=='room':
        x,r = sf.read(ref)
        ref = out/'room-input.wav'
        sf.write(ref,np.pad(x,(r,round(.6*r))),r)
        words = '[Chorus]\n'+lyrics
    if repeat>1:
        x,r = sf.read(ref)
        x = np.pad(x,(0,round(.60*r)))
        ref = out/(name+'-input.wav')
        sf.write(ref, np.concatenate([x]*repeat), r)
        words = '\n'.join(['[Chorus]\n'+lyrics]*repeat)
    args = [cli,'--task','gen','--family','ace_step','--model',str(model),
            '--backend','cuda','--session-option','ace_step.mem_saver=true',
            '--session-option','ace_step.vae_tile_frames=128',
            '--session-option','ace_step.vae_tile_overlap_frames=24',
            '--session-option','ace_step.planner_weight_type=q8_0',
            '--session-option','ace_step.text_encoder_weight_type=q8_0',
            '--task-route',route,'--audio',str(ref),'--text',
            'Korean pop ballad, solo female singer, dry studio a cappella, clear Korean diction, intimate expressive soft breathy phrasing, smooth legato, no accompaniment',
            '--lyrics',words,'--language','ko','--num-inference-steps','36',
            '--guidance-scale',str(cfg),'--seed',str(seed),'--request-option',
            f'audio_cover_strength={strength}','--out',str(out/(name+'.wav')),'--log']
    with (out/(name+'.log')).open('w') as log:
        subprocess.run(args,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=420)
    if name=='room':
        y,s=sf.read(out/'room.wav')
        sf.write(out/'room-take.wav',y[s:],s)
    if repeat>1:
        y,s=sf.read(out/(name+'.wav'),always_2d=True)
        length=round(len(x)*s/r)
        assert abs(len(y)-repeat*length)<.01*s
        for i in range(repeat):
            sf.write(out/f'{name}-{i+1}.wav',y[i*length:(i+1)*length],s)
    print(name,flush=True)

if __name__=='__main__':
    cases = {
        'direct':(source,42,1,5),
        'direct2':(source,1024,.78,6),
        'room':(source,42,1,5),
        'kr':(out/'korean.wav',42,1,5),
        'kr2':(out/'korean.wav',108,.90,5,'cover-nofsq'),
        'guide':(out/'singer.wav',42,1,5),
        'guide2':(out/'singer.wav',1024,.90,4,'cover-nofsq'),
        'repeat':(out/'clear-rvc.wav',1234,1,5,'cover',3),
    }
    for name in sys.argv[1:]:
        if name=='score':
            print(score()[0])
        else:
            cover(name,*cases[name])
