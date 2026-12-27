"""Build the local audition manifest without trimming generated material."""
from auto_compare import D,source
import json,shutil
from pathlib import Path
import soundfile as sf
import numpy as np
shutil.copyfile(source,D/'raw.wav')
def meta(path):
    x,h=sf.read(D/path)
    assert np.isfinite(x).all() and abs(x).max()>.001
    return dict(file=path,duration=len(x)/h,gain=float(np.sqrt(np.mean(x*x))))
rows=[
 ('yue','YuE2','자동 ABC 악보','자동 채보를 참고한 자유 생성입니다. 시범보다 길며 추가 가사가 들립니다.'),
 ('ace','ACE-Step 1.5','원음 커버','시범 원음과 가사를 함께 입력했습니다. 첫 줄이 허밍으로 들립니다.'),
 ('scylla','Scylla’s Band','한국어 악보 합성','자동으로 찾은 음절 구간별 대표음과 길이를 사용했습니다.'),
 ('chiaki','CHiAKi','DiffSinger · 한국어','시범의 음높이 곡선과 자동 음절 배치, CHiAKi 발음 길이 예측을 사용했습니다.'),
 ('tiger','TIGER','DiffSinger · 한국어','CHiAKi와 같은 자동 음절 배치와 발음 길이를 적용해 음원 차이를 들을 수 있습니다.')]
tracks=[]
ref=meta('raw.wav')
allfiles=[ref]
for name,label,method,detail in rows:
    sep=name in ('ace','yue')
    takes=[meta(name+'.wav'),meta(name+'/vocals.wav' if sep else name+'.wav'),meta(name+'-rvc.wav')]
    allfiles.extend(takes)
    tracks.append(dict(name=label,method=method,detail=detail,separated=sep,takes=takes))
    print(label,round(takes[0]['duration'],2))
level=min(x['gain'] for x in allfiles)
for x in allfiles:x['gain']=level/x['gain']
payload=json.dumps(dict(tracks=tracks,raw=ref),ensure_ascii=False)
(D/'index.html').write_text(Path('chorus/auto_listen.html').read_text('utf8').replace('=MANIFEST;', '='+payload+';'),encoding='utf8')
