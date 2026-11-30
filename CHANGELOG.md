# 바뀐 것

## 0.3.0 — 2026-11-30

### Added
- `k-life:kr-stay-search` 에 여기어때 확인 단계 — 스크립트로 긁지 않고, 에이전트에게 브라우저 도구가 있을 때만 검색 3 ~ 4 쪽 · 상세 8 쪽 안쪽을 사람이 보듯 읽는다. 로그인 · 쿠폰 · 예약 · 결제는 하지 않고, CAPTCHA · 차단이면 우회하지 않고 멈추며, 브라우저 도구가 없으면 "여기어때는 확인 못 함" 과 검색 주소를 사용자에게 건넨다.
- 모텔 · 게스트하우스 규칙 — 기준 인원 · 추가 요금으로 비교, 성인 3 명 이상이면 성별 구성을 묻고 혼숙 불가 숙소 거르기, 입실 시각 · 입실 전 주차, 차종 확인, "도보" 예약은 주차 불가, 회원가는 "회원가(로그인)" 표시, 두 출처 가격 나란히.
- `stay_search.py table` 의 입실 칸 — `getStayDetail` 의 `ratePlan.checkInTime`(예 `15:00:00` → `15:00`)을 적고, 값이 없으면 빈칸.

### Changed
- SKILL.md 의 나가는 곳에 www.yeogi.com(검색어 · 날짜 · 인원, 브라우저 도구가 있을 때만)이 더해졌고, 보고의 출처는 실제로 본 곳만 적는다(여기어때를 읽었으면 표 머리의 "MyRealTrip 만 조회" 줄을 고친다). 주차 · 보고 단계는 6 · 7 단계로 밀렸다.
- README 의 나가는 곳 · 하지 않는 것, `cockpit/recommend.json` 의 sends · risk, `plugin.json` · `marketplace.json` 의 설명을 맞췄다.

### Verification
- `python3 plugins/k-life/skills/kr-stay-search/scripts/stay_search.py --self-test` (입실 칸 시험 포함, `self-test ok`)
- `python3 plugins/k-life/skills/kr-rent-search/scripts/actual_rent.py --self-test`
- `python3 plugins/k-life/skills/kr-rent-search/scripts/commute_odsay.py --self-test`
- `ast.parse(feature_version=(3, 9))` 로 `stay_search.py` 문법 확인(3.9 로 실행하지는 않았다)
- `python3 -m json.tool` 로 `plugin.json` · `marketplace.json` · `cockpit/recommend.json` 확인

### Notes
- 여기어때 단계는 2026-11-30 운영자가 사이트를 직접 확인한 내용으로 썼고, 스킬이 브라우저로 처음부터 끝까지 돌아 본 적은 아직 없다. 페이지 구조가 바뀌면 "못 읽음" 으로 적게 했다.
- 스크립트의 표 머리 출처 줄은 여전히 "MyRealTrip 만 조회" 다. 여기어때를 읽었으면 최종 보고에서 에이전트가 고친다.
- 야놀자는 조회하지 않는다.

## 0.2.0 — 2026-11-30

### Added
- 스킬 `k-life:kr-stay-search` — 국내 숙소 찾기. 날짜 · 인원 · 주차에 맞는 객실만 남겨 방 1박 가격과 1인당 가격, 방문지까지 직선거리, 주차 확인 항목을 한 표로 만든다.
- `scripts/stay_search.py`(search · detail · geocode · table · `--self-test`) — 표준 라이브러리만 쓰고, 마이리얼트립 공개 MCP 를 HTTP 로 직접 부른다. 키 불필요.
- 침대 구성으로 수용 인원을 세는 규칙(객실 속성의 "성인 N명" 은 검색한 인원을 되돌려 줄 뿐이라 쓰지 않는다), 도보 전용 요금 거르기, 지역 밖 숙소 거르기, 429 재시도.

### Changed
- `plugin.json` · `marketplace.json` 의 설명과 낱말이 두 스킬을 모두 가리킨다.
- README 의 스킬 표 · 함께 쓰는 것 · 나가는 곳 · 하지 않는 것 · 시험, `cockpit/recommend.json`, `cockpit/checklist-row.md` 를 두 스킬 기준으로 고쳤다.

### Verification
- `python3 plugins/k-life/skills/kr-stay-search/scripts/stay_search.py --self-test`
- `python3 plugins/k-life/skills/kr-rent-search/scripts/actual_rent.py --self-test`
- `python3 plugins/k-life/skills/kr-rent-search/scripts/commute_odsay.py --self-test`
- 실제 조회 end-to-end 한 번(search → detail → table)을 돌려 표가 나오는 것을 확인했다.

### Notes
- 조회 출처는 마이리얼트립 한 곳이다. 야놀자 · 여기어때는 공개 API 가 없어 조회하지 않는다.
- 주차 요금 · 대수 같은 조건은 API 응답에 없어 표에 "확인 필요" 로 남는다.
- Python 3.9 호환은 문법 파싱(`ast.parse`, feature_version 3.9)으로만 확인했고 3.9 로 실행하지는 않았다.

## 0.1.0 — 2026-11-30

첫 판 — kr-rent-search.
