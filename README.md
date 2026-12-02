# 매치보드 — 경기 분석 사이트

NBA·KBL·주요 축구 경기 목록 → 경기를 누르면 분석 화면(전력 비교 · 선수 · 부상 · 모델 예측 · 라인/배당 이동).

## 구조

| 폴더 | 내용 |
|---|---|
| `site/` | 공개되는 정적 사이트 (`index.html`, 팀 로고, `data/<날짜>.json`) |
| `pipeline/` | 데이터 갱신 스크립트 (`run.py`가 전체 실행) |
| `model/` | NBA 베팅 보드 모델 (포세션 시뮬, 팀 레이팅, ESPN 박스스코어) |
| `.github/workflows/update.yml` | 자동 갱신 + GitHub Pages 배포 |

갱신 순서(`pipeline/run.py`): ESPN 일정·박스스코어·부상 → 선수 기록 → 팀 레이팅 일일 갱신 → 팀 3점 프로필 → API-Sports 배당(키가 있을 때) → 오늘·내일 경기 시뮬 5만 회 → `site/data/*.json`.

## 처음 설정 (한 번만)

1. 이 폴더를 GitHub 저장소로 올립니다 (예: `matchboard`, 공개 저장소면 Pages·Actions가 무료).
2. 저장소 **Settings → Secrets and variables → Actions → New repository secret**
   - 이름 `APISPORTS_KEY`, 값에 API-Sports 키 입력. (키는 사이트에 노출되지 않아요.)
3. **Settings → Pages → Build and deployment → Source: GitHub Actions**
4. **Actions** 탭 → "데이터 갱신 + 사이트 배포" → **Run workflow** 로 첫 실행.
   첫 실행은 ESPN 캐시가 없어 5~10분 걸리고, 그 뒤로는 1~2분이에요.
5. 주소: `https://<GitHub 아이디>.github.io/<저장소 이름>/`

## 갱신 주기

- 매시간 + 한국 시간 08~12시(NBA 경기 시간)에는 20분마다. NBA 점수는 페이지에서 1분마다 ESPN으로 직접 받아요.
- 배당(API-Sports 무료 플랜, 하루 100회): 오늘 경기는 4시간, 내일 경기는 12시간 간격. 유료로 바꾸면 `update.yml`에 `ODDS_HOURS: "1"` 환경변수를 추가하면 돼요.

## 로컬에서 돌리기

```bash
pip install -r requirements.txt
APISPORTS_KEY=... python3 pipeline/run.py
cd site && python3 -m http.server 8000   # http://localhost:8000
```
