# 서윤과 후렴 만들기

## 자동 가창 비교

[다섯 가지 자동 생성 결과](http://127.0.0.1:7883/)는 기존 작업실과 별도로 실행한다. 서버를 다시 열 때 프로젝트 루트에서 `runtime/voice-env/Scripts/python.exe -m http.server 7883 --bind 127.0.0.1 --directory outputs/auto-chorus`를 사용한다.

입력은 outputs/chorus-compare/raw.wav와 auto_compare.py 안의 네 줄이다. 이전 E/F의 음절 경계와 변환 파일은 사용하지 않는다. 같은 멜로디를 참조하더라도 음악 생성 모델은 음을 바꾸거나 가사를 생략할 수 있다. 시드 42를 지정한 단일 실험이며 모델의 평균 성능으로 해석하지 않는다.

이 PC에서 재현할 때 다음 순서로 실행한다. 마지막 두 단계에서 7881 서버가 필요하다. 원본과 렌더 결과는 로컬에만 보관한다.

~~~powershell
runtime/voice-env/Scripts/python.exe chorus/auto_compare.py extract yue ace
runtime/voice-env/Scripts/python.exe chorus/auto_svs.py
runtime/voice-env/Scripts/python.exe chorus/auto_scylla.py
runtime/voice-env/Scripts/python.exe chorus/auto_voices.py chiaki tiger scylla ace yue
runtime/voice-env/Scripts/python.exe chorus/auto_player.py
~~~

- YuE2 3B Q4_0 + F16 VAE는 음표 시작점에 맞춰 추정한 템포의 16분음표 ABC를 받는다. ACE-Step 1.5 Turbo Q8_0은 원음을 cover 경로로 받는다. 두 모델은 보컬 분리본도 제공한다.
- DiffSinger는 검출한 무성 구간과 스펙트럼 변화, 가사 길이로 음절을 배치하고 발음 길이를 예측한다. 한국어 연음 규칙은 일부만 구현했다. 두 음원에 같은 발음 길이와 연속 음높이, 같은 강약 전사 방식을 사용한다. Vocal / Guide Vocal: [CHiAKi v1.8.3 (DiffSinger)](https://huggingface.co/chiakic/chiaki-diffsinger). [TIGER v106](https://github.com/spicytigermeat/tiger_diffsinger)은 개인 비상업 청취용이다.
- [Scylla’s Band 한국어판](https://huggingface.co/acidsound/scyllasband)은 같은 자동 음절 경계의 대표 음높이로 JSON 악보를 생성한다. 사용한 리비전은 c35977cd117fc789b1be80926a83d55e91dd64b8이다.

[작업실](http://127.0.0.1:7881/)은 v0.8과 독립적으로 작동하는 로컬 실험이다. 서버가 꺼져 있으면 프로젝트의 open-chorus.cmd를 실행한다. Ollama가 실행되어 있어야 하며 브라우저에서 127.0.0.1 주소를 사용한다.

1. 후렴의 장면이나 분위기를 글로 대화한다. 가사 없이 먼저 녹음해도 된다.
2. 3~15초 동안 반주 없이 ‘라라라’로 시범을 들려주거나 파일을 연다. 원음, 추정한 음과 쉼, 서윤으로 변환한 시범을 듣는다. 30초가 한도다. 화면의 10음 예시도 같은 분석·음성 모델을 거친다.
3. ‘이 멜로디로 작사 요청’을 누르거나 직접 가사를 쓴다. 한 음에 한 글자 정도로 쓰고 숨을 길게 쉬는 곳에 줄바꿈을 넣는다. 제안은 반영하기를 눌러야 가사에 들어간다.
4. 가사를 눌러 한 줄에만 지시하거나 ‘전체로’를 누른다. 가사 가이드를 만들려면 ‘서윤에게 불러달라고 하기’를 누른다. 각 결과를 WAV로 저장할 수 있다. 예시 가사와 다른 가사를 쓰려면 직접 쓰기로 교체한다.
5. 음원은 임시로 탭에만 있다. 대화 및 가사, 행 메모는 이 브라우저의 로컬 저장소 한 세션에 남는다. 새로 시작하면 지워진다. 앱이 학습에 자동으로 쓰지 않는다.

## 로컬 구성

- Ollama qwen3:8b는 대화와 작사를 맡는다. 현재 노트, 최근 10개 메시지, 추정 음높이와 시간이 로컬 Ollama로 전달된다. Gemini API는 사용하지 않는다. GPU에 30개 레이어를 요청한다.
- runtime/voice-env, runtime/rvc-train, models/voice/official 아래의 기존 RMVPE·HuBERT, outputs/voice-test/casting/runs/20261226-145434-c9fd의 rain-320.pth와 rain-bank.pt를 사용한다. 서윤은 실험용 이름이다. 모든 가창에 이 모델을 고정한다. 로컬 실험 파일은 저장소에 포함되지 않는다.
- 한국어 발음은 Windows의 Microsoft Heami Desktop으로 만들고 발음 특징을 허밍의 시간에 맞춰 RVC로 합성한다. 마이크는 시범용이며 지시 전사는 아직 없다. 악기 반주·정밀 음절 정렬·감정 표현 제어는 지원하지 않는다. 한글 이외 글자는 가창에서 생략된다. 끊어 부른 음이나 강한 비브라토는 음표 수가 다르게 잡힐 수 있다.
- 실제 모델을 쓰는 점검은 서버를 켠 상태에서 node tests/chorus_live.cjs로 실행한다. 기존 UI 테스트용 jsdom이 필요하다.

## 음악 특화 학습을 판단하는 방법

현재의 보컬 클립과 가수 체크포인트는 음색 학습 자료다. 대화 모델을 위한 검수된 지시·수정·채택 예시와는 용도가 다르다. 우선 같은 과제에서 가사 음절 수, 구절 유지, 수정 대상 준수, 가사 채택 여부를 기록한다. 원문과 수정본을 학습용으로 쓰려면 사용자가 허용한 자료만 별도로 선별하고 평가용 곡은 분리한다. 저작 도구의 박자 계산이나 음성 합성 결함은 해당 도구에서 해결한다. 반복되는 작사·대화 실패가 충분히 모이면 그때 별도의 LoRA 실험과 기본 모델을 비교한다.
