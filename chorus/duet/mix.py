"""Make synchronized solo, duet and a cappella previews of 비 오는 창가."""
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy.signal import butter,sosfiltfilt
from scipy.ndimage import uniform_filter1d

ROOT=Path(__file__).resolve().parents[2]
p=ROOT/'outputs/voice-test'
src=p/'casting/220859-4c201d1a'
work=p/'duet'
folder=work/'listen'
folder.mkdir(exist_ok=True)
def load(path):
    y,hz=sf.read(path)
    assert hz==44100
    return y
s=44100
base=load(src/'instrumental.wav')
ref=load(src/'vocals.wav').mean(axis=1)
n=len(ref)
time=np.arange(n)/s
def fade(a,b):
    return .5-.5*np.cos(np.pi*np.clip((time-a)/(b-a),0,1))
def env(y,ms):
    return np.sqrt(np.maximum(0,uniform_filter1d(y*y,round(ms*s/1000))))
def rms(y):return np.sqrt((y*y).mean())
def high(y,cut):
    return sosfiltfilt(butter(2,cut,'highpass',fs=s,output='sos'),y)
target=env(ref,470)
gate=np.clip(env(ref,190)/.002,0,1)
def vocal(name):
    raw=load(work/(name+'.wav'))
    y=high(raw,75)
    y+=high(y,4700)*.18
    y*=rms(ref)/rms(y)
    ratio=np.clip((target+.003)/(env(y,470)+.003),.35,2.6)
    y*=uniform_filter1d(ratio,8820)**.82
    y=(y+.20*high(ref,5900))*gate
    return y*rms(ref)/rms(y)
def place(y,pan):
    # Short, quiet stereo early reflections, common to both singers.
    z=y[:,None]*np.stack([np.sqrt(1-pan),np.sqrt(1+pan)],axis=-1)
    for delay,side,gain in [(26,0,.053),(33,1,.047),(57,1,.032),(62,0,.029),(85,0,.014),(92,1,.016)]:
        d=round(delay*s/1000)
        z[d:,side]+=gain*y[:-d]
    return z
a=vocal('seoyun')
b=vocal('guest')
bridge=fade(8.1,8.69)
hook=fade(17.55,18.16)
end=fade(30.17,31.28)
chorus=hook-end
first=1-bridge+end
second=bridge-hook
parts={}
def alternate(name):
    guest=b if name=='guest' else vocal(name)
    # Same guide, slightly different onset times in the chorus.
    shift=.011+.006*np.sin(2.65*time)+.003*np.sin(4.2*time)
    aligned=np.interp(time-shift,time,guest)
    lead=place(a*(first+.78*chorus),-.21*chorus)
    partner=place(b*second+.695*aligned*chorus,.24*chorus)
    parts[name]=partner
    return lead+partner
renders={'octave':alternate('lower'),'harmony':alternate('harmony'),'unison':alternate('guest'),
         'solo':place(a,np.zeros(n)),'partner':place(b,np.zeros(n))}
for name,key in [('lower','octave'),('harmony','harmony'),('guest','unison')]:
    y=parts[name]
    sf.write(folder/(key+'-guest.wav'),y*.89/abs(y).max(),s)
# One gain per group so a switch never changes the backing track's level.
for vocal_only in (False,True):
    mixes={key:y if vocal_only else y+base for key,y in renders.items()}
    peak=max(abs(y).max() for y in mixes.values())
    for key,y in mixes.items():
        v=y*.915/peak
        assert np.isfinite(v).all()
        dest=folder/(key+('-vocal' if vocal_only else '')+'.wav')
        sf.write(dest,v,s,subtype='PCM_16')
        print(dest.name,round(20*np.log10(rms(v)),2),round(20*np.log10(abs(v).max()),2))
sf.write(folder/'original.wav',load(src/'input.wav'),s)
q=load(p/'casting/233236-d43cca48/233236-d43cca48_2060.wav')
sf.write(folder/'reference.wav',q*.82/abs(q).max(),s)
