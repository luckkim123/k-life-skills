# agentic-cockpit 체크리스트 행

`docs/checklist/third-party.md` 표에 넣을 꼴이다. 처분 칸은 cockpit 의 판단이라 비워 둔다(ADR-0059).

| Kind | Name | Path | What it does | What it guards against | Also in | Category | Disposition | Reason |
|:--|:--|:--|:--|:--|:--|:--|:--|:--|
| plugin | k-life@k-life-skills | `settings.json enabledPlugins` | 한국 생활 스킬 모음 (출근용 월세 집 찾기, 국내 숙소 찾기) | n/a (capability, not a guard) | k-skill real-estate-search · jibsa | K11 pack |  |  |
| skill | k-life:kr-rent-search | `k-life-skills/k-life/0.3.0/skills/kr-rent-search/SKILL.md` | 한국 월세 집 찾기 — 매물 검색, 실거래 월세 대조, 통근 시간 · 교통비, 미끼 매물 · 근생 · 동명 역 · 내려간 매물 점검 | n/a (capability, not a guard) | k-skill real-estate-search · daangn-realty-search · jibsa | K11 pack |  |  |
| skill | k-life:kr-stay-search | `k-life-skills/k-life/0.3.0/skills/kr-stay-search/SKILL.md` | 한국 국내 숙소 찾기 — 날짜 · 인원 · 주차에 맞는 객실만 남겨 방 1박 · 1인당 가격, 방문지 거리, 침대 구성 수용 판정, 도보 전용 요금 · 지역 밖 숙소 점검, 브라우저 도구가 있으면 여기어때 가격 · 모텔 규칙 확인 | n/a (capability, not a guard) | k-skill-proxy · MyRealTrip MCP | K11 pack |  |  |

갈래(lane)는 `answer`(조회 · 요약)가 맞고, 표를 엑셀로 건네는 단계는 `document` 다.
