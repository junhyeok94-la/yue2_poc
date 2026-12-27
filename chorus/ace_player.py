from ace_lyrics import OUT,D,lyrics
import json,shutil
import numpy as np
import soundfile as sf
from pathlib import Path

dest=D/'lyrics'
dest.mkdir(exist_ok=True)
metrics=json.loads((OUT/'metrics.json').read_text())
lines=json.loads((OUT/'comp.json').read_text('utf8'))
align=json.loads((D/'alignment.json').read_text('utf8'))
parts=[['전체',0,11.4]]
i=0
for line in lyrics.splitlines():
    j=i+len(line.replace(' ',''))
    end=(align[j][1]+align[j-1][2])/200 if j<len(align) else 11.4
    parts.append([line,parts[-1][2] if i else 0,end])
    assert parts[-1][1]<end
    i=j
mix=None
for (_,start,end),line in zip(parts[1:],lines):
    k=line['choice']
    x,h=sf.read((D if k=='ace' else OUT)/(k+'.wav'),always_2d=True)
    if mix is None:
        mix=np.zeros((round(11.4*h),x.shape[1]))
        rate=h
    assert rate==h
    times=np.arange(len(mix))/h
    ramp=lambda t: np.clip(.5+t/.06,0,1)
    window=(ramp(times-start) if start else 1)*(ramp(end-times) if end<11.4 else 1)
    mix+=np.pad(x,((0,max(0,len(mix)-len(x))),(0,0)))[:len(mix)]*window[:,None]/np.sqrt(np.mean(x*x))
sf.write(OUT/'mix.wav',.93*mix/abs(mix).max(),rate)
choices=[
 ('mix','자동 선별','ACE-Step 원음','첫 줄과 마지막 줄은 다른 ACE-Step 테이크, 가운데 두 줄은 이전 2번입니다. 호흡 사이를 자동으로 연결했습니다.'),
 ('comp','자동 선별 · 서윤','2번의 음높이 적용','선별된 가창의 발음 특징에 이전 2번 보컬의 음높이를 적용한 서윤 버전입니다.'),
 ('ace','이전 2번','허밍 → ACE','지난 실험의 기준 결과입니다.'),
 ('guide','발음 가이드','Heami + 서윤 → ACE','시범 선율에 한국어 발음을 자동으로 얹고 ACE-Step에 전달했습니다.'),
 ('tiger','가창 가이드','TIGER → ACE','같은 허밍의 음높이와 자동 배치를 이용한 TIGER 가창을 입력했습니다.'),
 ('lead','도입부 추가','발음 가이드 + 앞 구절','마지막 구절을 앞에 한 번 배치하고 생성 후 그 길이만큼 자동으로 제거했습니다.'),
 ('lead2','가창 도입부','TIGER + 앞 구절','TIGER를 사용해 앞 구절 추가 방식을 시험했습니다.'),
 ('raw','내 허밍','시범','교체 전의 원음입니다.'),
 ('soft','강도 0.75','허밍','커버 강도만 낮춘 결과입니다.'),
 ('chiaki','CHiAKi','가창 가이드','한국어 CHiAKi 자동 가창에서 시작했습니다.'),
 ('detail','세부 유지','발음 가이드','cover-nofsq 경로를 이용했습니다.'),
 ('plain','원음 재생성','허밍','다른 시드와 발음 강조 프롬프트, 구간 표기 없는 가사입니다.'),
 ('clarity','명료도 1','발음 가이드','발음 강조 · 시드 1234'),
 ('retry','명료도 2','발음 가이드','발음 강조 · 시드 2026'),
 ('lyric','명료도 3','TIGER','발음 강조 · 시드 1234'),
 ('clear','명료도 4','TIGER','발음 강조 · 강도 0.875 · 시드 2026')]
rows=[]
for k,title,label,note in choices:
    path=(D if k in ('raw','ace') else OUT)/(k+'.wav')
    x,h=sf.read(path)
    assert .01>abs(len(x)/h-11.4) and np.isfinite(x).all() and abs(x).max()>.001
    shutil.copyfile(path,dest/path.name)
    rows.append(dict(file=path.name,title=title,label=label,note=note,raw=k=='raw',extra=len(rows)>=5,gain=float(np.mean(x**2)**.5)))
l=min(r['gain'] for r in rows)
for r in rows:r['gain']=l/r['gain']
doc=Path('chorus/ace_listen.html').read_text('utf8').replace('=MANIFEST;', '='+json.dumps(dict(rows=rows,parts=parts),ensure_ascii=False)+';')
(dest/'index.html').write_text(doc,'utf8')
print(parts)
