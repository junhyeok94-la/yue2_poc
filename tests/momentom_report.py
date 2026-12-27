"""Make a local, script-free listening notebook comparison from a captured run."""
from pathlib import Path
from html import escape
import sys,json

folder=Path(sys.argv[1])
run=json.loads((folder/"replay.json").read_text("utf8"))
raw=json.loads((folder/"responses.json").read_text("utf8"))
control=run["control"]
new=run["new"]
def e(value):
    return escape(str(value))


def order(text):
    return " → ".join(e(l.strip("[]")) for l in text.splitlines() if l.startswith("["))


def item(m,old=False):
    text=m["text"].replace(m.get("lyrics",""),"").strip()
    body="<p>"+e(text)+"</p>" if text else ""
    if m.get("lyrics"):
        body+="<pre>"+e(m["lyrics"])+"</pre>"
    if m.get("plan"):
        p=m["plan"]
        body+="<aside>"+e(p["part"])+" · "+e(p["brief"])+"<br>"+e(p.get("cue",""))+"</aside>"
    for x in m.get("changes",[]):
        body+="<aside><b>"+e(x["part"])+"</b>　"+e(x["cue"])+"</aside>"
    if m.get("production"):
        note=m["production"]
        source=note["source"]
        body+="<aside><b>프로듀싱 메모 · "+e(source.get("short",source["title"]))+" PDF "+e(source["page"])+"쪽</b><br>"+e(note["principle"])
        if note["idea"]:
            body+="<br><b>이 곡에 적용한다면</b>　"+e(note["idea"])
        body+="</aside>"
        body+="<details><summary>"+e(source["title"])+" · 원문</summary><small>"+e(source["excerpt"])+"</small></details>"
    return body


html="""<!DOCTYPE html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Momentom · 서윤과의 네 번의 대화</title>
<style>
body{margin:0 auto;max-width:980px;padding:48px 24px 100px;font:16px/1.75 'Malgun Gothic',sans-serif;color:#192420;word-break:keep-all}
h1,h2,h3{letter-spacing:-.045em;line-height:1.45}h1{font-size:38px;margin:8px 0}h2{font-size:21px;margin:12px 0 22px}
h3{font-size:16px;margin-top:0}section{border-top:1px solid #e1e9e5;margin-top:36px;padding-top:30px}
small,aside{font-size:14px;color:#52695f}aside{padding:8px 0}strong,em{color:#00764e;font-weight:bold;font-style:normal}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:20px}article{background:#f6f8f7;border-radius:16px;padding:22px;min-width:0}
article+article{background:#f0f8f4}pre{white-space:pre-wrap;font:inherit;border-left:2px solid #99c9b2;padding-left:15px}summary{cursor:pointer;color:#00764e}
@media(max-width:700px){.grid{grid-template-columns:1fr}h1{font-size:30px}body{padding:24px 15px}}
</style>
<strong>한 소절　 /　작업실 검증</strong><h1>Momentom · 같은 네 번의 대화</h1>
<p>이전 열은 실제 대화 기록, 개선 후 열은 별도 저장소에서 같은 요청을 순서대로 입력해 얻은 한 번의 실행 결과다. 두 번째 안을 원고 뒤에 붙인 뒤 세 번째 질문을 했다. 새 가사로 인해 이후의 문맥은 서로 다르다.</p>
<p>로컬 Qwen3 8B가 가사와 장면을 제안한다. 앱이 구성 후보와 연출 선택지를 제공하고 호흡 분할, 음절 수, 일부 설명 문구와 삽입 위치를 결정한다. 프로듀싱 메모는 BGE-M3로 찾은 영문 단락과 사전에 정리한 핵심 원리를 바탕으로 Qwen이 적용 방법을 제안한다. 가중치를 학습하지 않았다. 재연 중 발견한 문제를 수정한 뒤 다시 실행했으므로 독립적인 평가 자료로 보기는 어렵다.</p>
<details><summary>처음 원고</summary><pre>"""+e(run["initial"])+"""</pre></details>"""
for i,(turn,old,step) in enumerate(zip(run["turns"],run["old"],raw)):
    response=step["response"]
    html+=f"""<section><strong>0{i+1}</strong><h2>{e(turn)}</h2><div class="grid">
    <article><h3>이전</h3>{item(old)}</article><article><h3>개선 후　<small>{step["ms"]/1000:.1f}초</small></h3>
    {item(response)}<small>{"표현 재작성" if response.get("repaired") else ""} {"응답 재시도" if response.get("attempts",1)>1 else ""}</small></article></div></section>"""
html+=f"""<section><strong>원고 보존 확인</strong><h2>마지막 후렴 앞에 무엇이 바뀌었나</h2>
<p>이전　{order(run['old'][-1]['lyrics'])}</p><p>재연　{order(new['lyrics'])}</p>
<details><summary>새 대화의 최종 원고 보기</summary><pre>{e(new['lyrics'])}</pre></details>
<h2>추가 검증 · 똑같은 2절과 후렴을 두고 비교</h2>
<p>위의 대화와 별개로, 이전의 실제 네 구간 원고를 복원했다. 마지막 후렴 직전에 브리지를 넣는 계획을 지정한 뒤 ‘진행해’를 보낸 삽입 테스트다.</p>
<div class="grid"><article><h3>기존 네 구간</h3><pre>{e(control["base"])}</pre></article>
<article><h3>삽입 후 다섯 구간</h3><pre>{e(control["new"])}</pre></article></div></section>
<p><small>자동화한 화면 이벤트와 실제 로컬 서버로 검증했다. 기존 곡과 음원에 적용하지 않았다. 음악성은 직접 판단할 항목이며 이번 검증은 대화와 편집에 한정한다.</small></p></html>"""
assert control["new"].replace(control["change"]["after"]+"\n","",1)==control["base"]
(folder/"comparison.html").write_text(html,encoding="utf8")
