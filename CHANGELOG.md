# 바뀐 것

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
