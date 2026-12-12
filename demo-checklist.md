# Binwise 데모 영상·제출 체크리스트 (Arbiter Hacks V1)

- 마감: **2026-12-21 14:00 KST** (현지 12-20 21:00 PST). 남은 기간 9일.
- 트랙: **Theme — Rethinking Waste** (한 트랙에만 제출 가능, 마감 전까지 변경 가능)
- 필수: **공개 코드 저장소** + **2~3분 데모 영상(YouTube 또는 Vimeo, 공개)** + 설명문. 저장소나 영상이 없으면 **실격**.
- 우리 상태: 엔진·콘솔·테스트·README·설명문 완성. **공개 저장소·라이브 콘솔 공개 완료** (https://github.com/ssydaily05-pixel/binwise-collection · https://ssydaily05-pixel.github.io/binwise-collection/). 남은 것은 **데모 영상**과 Devpost 제출입니다.

## 0. 촬영 전 준비 (5분)

- [ ] 압축을 푼 폴더에서 `binwise.html`을 더블클릭 → 브라우저에 콘솔이 뜨는지 확인 (서버·인터넷 필요 없음)
- [ ] 창을 **가로로 넓게**(1280px 이상) 두면 지도와 사이드 패널이 나란히 보입니다
- [ ] 브라우저 확대 100~110%, 알림 끄기, 다른 탭 닫기
- [ ] 녹화: Windows `Win+Alt+R`(Xbox Game Bar) 또는 OBS. 마이크 테스트 먼저
- [ ] 아래 대본을 소리 내어 한 번 읽고 시간 재기 (약 2분 20초)

## 1. 영상 구성 (2~3분, 초 단위)

| 시간 | 화면 | 말할 내용 |
|---|---|---|
| 0:00–0:15 | 콘솔 첫 화면 (KPI 4장) | "부산의 아파트 단지 22곳, 수거함 308개를 28일 동안 돌려 봤습니다. 고정 요일 수거는 461번 넘쳤고, 같은 트럭 4대로 예측 수거를 하면 126번입니다." |
| 0:15–0:35 | 지도 · 슬라이더를 1일→28일로 넘기기 | "매일 아침 수거함마다 한 번씩 무게를 읽습니다. 이 지도에서 빨간 원이 지금 넘친 수거함, 선이 오늘 트럭 경로입니다." |
| 0:35–0:55 | 오른쪽 사이드 패널 (선택한 단지의 bin 목록) | "수거함 하나를 보면 왜 오늘 비웠는지 나옵니다 — 'forecast to overflow today', 'truck already at this yard'. 이유가 없는 수거는 없습니다." |
| 0:55–1:15 | ▶ 재생 → 12~14일 (Depot closed) | "12일부터 사흘간 수거장이 문을 닫습니다. 고정 요일은 이 사흘에 9·30·94개가 넘칩니다. Binwise는 0·1·21개입니다 — 전날 미리 당겨오기 때문입니다." |
| 1:15–1:35 | 정책 토글 Binwise ↔ Baseline (15일) + 사이드 패널 | "다시 문 연 날입니다. 고정 요일은 100개가 넘치는데, Binwise는 63개입니다. 트럭 4대가 하루에 다 못 비우기 때문이고, 그래서 급한 곳부터 갑니다. 남은 건 다음 날로 미루고 'deferred'로 기록합니다." |
| 1:35–1:55 | Impact 탭 (표 + 함대 곡선) | "결과: 넘침 72.7% 감소, 길에 쏟아진 쓰레기 75.7% 감소, 주행거리 4.2% 감소, 비용 8% 감소. 트럭을 3대만 쓰면 어떻게 되는지도 이 곡선에 있습니다." |
| 1:55–2:10 | Method & data 탭 (가정 목록) | "데이터는 합성입니다. 컨테이너 크기·밀도·1인당 배출량은 한국 아파트 기준으로 맞췄고, 가정은 전부 화면에 적어 뒀습니다." |
| 2:10–2:20 | README 또는 터미널 `python3 -m unittest` | "의존성 없는 파이썬 엔진, 테스트 27개와 화면 점검 16개가 1초 안에 돌아갑니다. 같은 씨앗이면 숫자가 그대로 재현됩니다." |

### 반드시 화면에 잡혀야 하는 것 (심사 대응)

- [ ] **수치 표** (넘침·쏟아진 양·거리·비용) — 주장이 아니라 화면에 있는 값
- [ ] **지도 위 빨간 수거함** (넘친 곳) 과 **초록 경로** (오늘 트럭)
- [ ] **결정 이유 문구** ("pre-holiday pull-forward", "truck already at this yard")
- [ ] **Baseline vs Binwise 같은 날 비교** (정책 토글)
- [ ] **함대 곡선**(2~6대) — 트럭 수를 늘리면 넘침이 어떻게 줄어드는지
- [ ] **가정·한계 화면** (합성 데이터, 모델링 안 한 것)

## 2. 업로드

- [ ] YouTube **공개(Public)** 업로드. 제목: `Binwise — forecast-driven waste collection (Arbiter Hacks V1)`
- [ ] 설명란 첫 줄에 저장소 URL, 둘째 줄에 데모 페이지 URL
- [ ] 길이 2~3분 **엄수** (3분 초과분은 보지 않습니다)
- [ ] 본인 목소리로 설명 (TTS 불필요·불가 아님, 본인 목소리가 자연스럽습니다)

## 3. Devpost 제출 폼에 넣을 것

- [ ] **About the project**: `submission.md`의 `## About the project` 이하 전체 복사
- [ ] **Theme 문단**: `submission.md`의 `## Theme paragraph` 부분 (Theme 트랙 필수 항목)
- [ ] **Built with**: Python, JavaScript, HTML5 Canvas, Clarke-Wright savings, 2-opt, Forecasting
- [ ] **Try it out 링크**: 저장소 URL + Pages URL (둘 다)
- [ ] **이미지 갤러리**: 콘솔 전체 화면 1장, 지도+사이드 패널 1장, Impact 표 1장 (스크린샷 3장 권장)
      스크린샷을 못 찍었으면 `docs/figures/`의 3장(넘침 추이·지표 변화·함대 곡선)만 먼저 올려도 됩니다. 캡션에 "plotted from the run"이라고 적어 주세요.
- [ ] **Demo video URL**: YouTube 공개 링크
- [ ] **트랙 선택**이 폼에 보이면 **Theme — Rethinking Waste** 선택
- [ ] 규정 동의 체크 → **Submit project** (제출 후에도 마감 전까지 수정 가능)

## 4. 세윤님이 직접 하셔야 하는 것

1. **빈 공개 저장소 만들기** — GitHub → New repository → 이름 `binwise-collection` → **Public** → README 체크 해제 → Create. 만들고 나면 제가 코드를 올리고 Pages를 켭니다.
2. (제가 올린 뒤) **Settings → Pages → Source: Deploy from a branch → `gh-pages` / (root) → Save**
3. **영상 촬영·업로드** (위 대본) — 화면 녹화는 누구나 가능하지만 목소리는 본인 것이어야 자연스럽습니다.
4. **최종 Submit 버튼**은 확인받고 누르겠습니다.
