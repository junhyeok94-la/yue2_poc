"""Render the audition player and a portable version with all WAVs included."""
from studio_audition import out, source, lyrics, D
from pathlib import Path
import numpy as np
import soundfile as sf
import json, base64

events=json.loads((out/'score.json').read_text('utf8'))
seconds=sf.info(source).duration
duration=seconds
parts=[['전체',0,duration]]
i=0
for line in lyrics.splitlines():
    j=i+len(''.join(line.split()))
    end=(events[j][1]+events[j-1][2])/200 if j<len(events) else duration
    parts.append([line,parts[-1][2] if i else 0,end])
    i=j
assert i==len(events)

takes=[
    ('direct','허밍 직결','ACE-Step Base','허밍 원본과 네 줄의 가사를 직접 입력했습니다. 첫 단어와 끝음을 비교해 보세요.'),
    ('direct-melody','서윤 · 발음 유지','DiffSingerKR + Base + RVC','한국어 모델의 발음에 허밍 직결 테이크의 음높이와 강약을 적용하고 서윤 음색으로 불렀습니다.'),
    ('kr','한국어 가이드','ACE-Step Base','한국어 가창 기본 설정의 원음을 가이드로 다시 생성했습니다.'),
    ('clear-rvc','서윤 · 악보','DiffSingerKR + RVC','자동 배치한 한국어 가창에 허밍의 음높이 흐름과 강약을 적용해 서윤의 음색으로 변환했습니다.'),
    ('direct-seoyun','서윤 · 허밍','ACE-Step Base + RVC','허밍 직결 테이크의 음색을 서윤으로 변환했습니다.'),
    ('ace','이전 2번','ACE-Step Turbo','앞선 비교에서 리듬이 좋았던 버전입니다.'),
    ('kr-seoyun','서윤 · 가이드','ACE-Step Base + RVC','한국어 가이드 테이크의 음색을 서윤으로 변환했습니다.'),
    ('kr-melody','서윤 · 발음 유지 Ⅱ','DiffSingerKR + Base + RVC','한국어 모델의 발음에 한국어 가이드 테이크의 음높이와 강약을 적용했습니다.'),
    ('guide2-aligned','서윤 · 발음 정렬','Base + DiffSingerKR + RVC','세부 유지 버전과 한국어 모델의 발음 특징을 자동 정렬해 섞었습니다.'),
    ('guide','서윤 가이드','ACE-Step Base','DiffSingerKR 기본 가창에 서윤 음색과 허밍 선율을 입힌 가이드를 Base가 다시 불렀습니다. 최종 음색은 달라집니다.'),
    ('guide2','세부 유지','Base · cover-nofsq','서윤 가이드의 오디오 특징을 직접 사용한 버전입니다.'),
    ('clear','한국어 가창','DiffSingerKR','가사와 허밍으로 뽑은 악보를 한국어 전용 모델이 부른 원음입니다. 자음 길이에 공통 설정을 적용했습니다.'),
    ('soft-rvc','서윤 · 악보 Ⅱ','자음 길이 비교','자음 길이를 조금 줄인 한국어 가창에 같은 방식으로 허밍의 음높이를 적용했습니다.'),
    ('korean','한국어 기본','DiffSingerKR','모델 기본 자음 길이를 쓴 원음입니다.'),
    ('singer','서윤 기본','DiffSingerKR + RVC','서윤 가이드로 사용한 보컬입니다.'),
    ('raw','내 허밍','원본','모든 버전의 출발점인 11.4초 녹음입니다.')]

rows=[]
for key,title,label,note in takes:
    path=(D if key in ('raw','ace') else out)/(key+'.wav')
    if not path.is_file(): continue
    if key=='raw': assert path.read_bytes()==source.read_bytes()
    x,s=sf.read(path)
    assert abs(len(x)/s-seconds)<.01 and np.isfinite(x).all() and np.max(abs(x))>.001
    rows.append(dict(title=title,label=label,file=('../' if path.parent==D else '')+path.name,
                     note=note,raw=key=='raw',extra=len(rows)>=6,gain=float(np.mean(x*x)**.5)))
target=min(row['gain'] for row in rows)
for row in rows: row['gain']=target/row['gain']
template=Path('chorus/ace_listen.html').read_text('utf8')
template=template.replace('ACE-Step 가사 비교','후렴 청취실').replace('ACE-Step 1.5　/　가사 전달력 실험','후렴 청취실　/　한국어와 리듬')
template=template.replace('Guide Vocal: CHiAKi (DiffSinger) v1.8.3 · TIGER v106 by tigermeat / neutrogic · 개인 비상업 청취용','DiffSingerKR · CODEJIN / CSD　　ACE-Step 1.5 Base · BF16 (텍스트 인코더 Q8)　　서윤 · RVC v2')
template=template.replace('나머지 실험 결과 듣기','다른 가이드와 발음 설정 듣기').replace('가사 버튼으로','버전을 누르면 현재 위치에서 이어집니다. 가사 버튼으로')
template=template.replace('download=item.file;', "download=item.file.split('/').pop();")
template=template.replace('repeat(auto-fit,minmax(170px,1fr))','repeat(3,1fr)')
template=template.replace('<script>', '''<details><summary>허밍 앞뒤에 여백을 둔 실험 · 13초</summary>
<p>ACE-Step Base에 앞 1초, 뒤 0.6초의 여백과 후렴 표시를 추가했습니다. 첫 단어가 줄고 마지막 단어가 반복됩니다. 시간 차이가 있어 별도 재생합니다.</p>
<audio id="room" controls preload="none" src="room.wav" style="width:100%"></audio></details>
<script>''')
template=template.replace('async function play(){',"""$('room').onplay=()=>{stop();repeat=false;draw()};
async function play(){
 $('room').pause();""")
def export(dest,assets):
    body=template.replace('=MANIFEST;','='+json.dumps(dict(rows=rows,parts=parts),ensure_ascii=False)+';')
    if assets:
        body=body.replace('src="room.wav"', 'src="data:audio/wav;base64,'+base64.b64encode((out/'room.wav').read_bytes()).decode()+'"')
        body=body.replace('const buffers={};','const buffers={};const data='+json.dumps(assets)+';')
        body=body.replace('fetch(f.file)','fetch(data[f.file])').replace('href=item.file','href=data[item.file]')
    dest.write_text(body,'utf8')
    print(dest,len(rows))
export(out/'index.html',{})
export(out/'listen.html',{r['file']:'data:audio/wav;base64,'+base64.b64encode((out/r['file']).read_bytes()).decode() for r in rows})
