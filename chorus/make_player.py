import base64,json
from pathlib import Path
import numpy as np
import soundfile as sf
folder=Path('outputs/chorus-compare')
media=[]
for name in ['a','b','c','direct','e','f','raw']:
    path=folder/(name+'.wav')
    samples,sr=sf.read(path)
    assert abs(len(samples)/sr-11.4)<.01 and np.isfinite(samples).all()
    rms=np.mean(samples**2)**.5
    media.append(dict(url='data:audio/wav;base64,'+base64.b64encode(path.read_bytes()).decode(),file=path.name,gain=float(rms)))
level=min(m['gain'] for m in media)
for m in media:
    m['gain']=level/m['gain']
print('playback gains',[m['gain'] for m in media])
(folder/'index.html').write_text(Path('chorus/listen.html').read_text('utf8').replace('=MEDIA;', '='+json.dumps(media)+';'),encoding='utf8')
