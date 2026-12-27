"""Render separate RVC stems against the original 44.1 kHz performance."""
from pathlib import Path
import sys
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly,butter,sosfiltfilt
from scipy.ndimage import gaussian_filter1d
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import voice
from voice import Voice,ROOT
lab=ROOT/'outputs/voice-test'
source=lab/'casting/220859-4c201d1a'
out=lab/'duet'
out.mkdir(exist_ok=True)
def main():
    model=Voice()
    t=model.t
    audio,s=sf.read(source/'vocals.wav')
    assert s==44100
    audio=sosfiltfilt(butter(4,50,'highpass',fs=s,output='sos'),audio.mean(axis=1))
    x=resample_poly(audio[:s*36],160,441)
    x=np.float32(.9*x/max(abs(x)))
    x=np.pad(x,16000,mode='reflect')
    with t.no_grad():
        f=model.pitch.infer_from_audio(x,thred=.03)[:len(x)//160]
        h=model.features(x)
        assert len(h)==len(f)
        # Repair two short octave slips in the shared pitch guide on the chorus.
        tune=f[100:-100]
        for start,end in [(2185,2220),(2240,2265)]:
            block=tune[start:end]
            block[(block>195)&(block<260)]*=2
        np.save(out/'pitch.npy',tune)
        def render(name,pitch):
            y=model.sing(h,pitch,False)[40000:-40000]
            y=resample_poly(y,441,400)
            y=np.pad(y,(0,len(audio)-len(y)))
            sf.write(out/(name+'.wav'),y,s,subtype='FLOAT')
            print(name,len(y),flush=True)
        render('seoyun',f)
        state=t.load(out/'guest-320.pth',map_location='cpu',weights_only=True)
        model.net.load_state_dict(state['weight'])
        model.bank=t.load(out/'guest-bank.pt',map_location='cuda',weights_only=True)
        # Keep the lead contour. Give the guest modest independent pitch drift.
        drift=gaussian_filter1d(np.random.default_rng(719).normal(size=len(f)),5)
        partner=f*2**((drift*0.31-.028)/12)
        render('guest',partner)
        render('lower',partner*.5)
        # Hand-arranged lower part in this take, preserve vibrato and note slides.
        part=[(0,0),(18,-7),(19.33,-9),(19.68,-8),(20.38,-9),(20.91,-7),
              (21.34,-9),(21.94,-10),(22.68,-9),(24,-7),(24.45,-10),
              (24.83,-9),(25.38,-8),(25.67,-9),(25.98,-8),(26.72,-9),
              (27.22,-9),(27.7,-8),(28.34,-10),(29.48,-7),(30.3,0)]
        shifts=np.zeros_like(f)
        for at,interval in part:
            shifts[round(100*(at+1)):]=interval
        render('harmony',partner*2**(gaussian_filter1d(shifts,2.1)/12))
if __name__=='__main__':main()
