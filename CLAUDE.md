# MS NBA 분석 사이트 — 채팅에서 수동으로 시켜도 예약 작업과 똑같이 한다
- 총평을 쓰거나 고치거나 경기를 분석할 때는 먼저 `model/style_guide.md` 를 처음부터 끝까지 읽는다. **"맨 앞. 사용자가 직접 쓴 분석 방식"이 1순위다.** 요약본이나 기억으로 대신하지 않는다.
- 한 단계도 빼지 않는다: 데이터 새로고침(`gh workflow run update.yml --ref main`, 60분 넘었으면) → 로토와이어 예상 선발과 부상 뉴스 → `python3 pipeline/factsheet.py D` → `python3 pipeline/flow.py D 경기id` (한 경기씩 끝까지 읽는다) → 저울질 → 글 → 반대로 재검증 → 급·조합(지침 10장) → `python3 pipeline/check_talk.py D`, `python3 pipeline/check_tier.py D --odds`, `python3 pipeline/check_tier.py D` 오류 0개 → 올리기.
- 이미 시작한 경기의 글과 픽은 고치지 않는다. 확정된 픽은 결장·복귀 소식이나 확인된 실수가 있을 때만 바꾸고 redo 에 이유를 남긴다.
- 규칙을 새로 받으면 전 규칙을 지우지 않고 위에 더한다. 사용자의 말을 요약하면서 뜻을 바꾸지 않는다.
- 언오버도 일반승·핸디와 똑같이 깊게 본다. `flow.py` 끝의 [15 총점]을 읽고 누가 속도를 정하는지, 최근 합계에서 3점 거품·연장·가비지를 빼도 같은 쪽인지 확인한 뒤 쓴다(지침 맨 앞 "언오버도 …" 참고).
