# agentic-cockpit 체크리스트 행

`docs/checklist/third-party.md` 표에 넣을 꼴이다. 처분 칸은 cockpit 의 판단이라 비워 둔다(ADR-0059).

| Kind | Name | Path | What it does | What it guards against | Also in | Category | Disposition | Reason |
|:--|:--|:--|:--|:--|:--|:--|:--|:--|
| plugin | k-life@k-life-skills | `settings.json enabledPlugins` | 한국 생활 스킬 모음 (첫 스킬: 출근용 월세 집 찾기) | n/a (capability, not a guard) | k-skill real-estate-search · jibsa | K11 pack |  |  |
| skill | k-life:kr-rent-search | `k-life-skills/k-life/0.1.0/skills/kr-rent-search/SKILL.md` | 한국 월세 집 찾기 — 매물 검색, 실거래 월세 대조, 통근 시간 · 교통비, 미끼 매물 · 근생 · 동명 역 · 내려간 매물 점검 | n/a (capability, not a guard) | k-skill real-estate-search · daangn-realty-search · jibsa | K11 pack |  |  |

갈래(lane)는 `answer`(조회 · 요약)가 맞고, 표를 엑셀로 건네는 단계는 `document` 다.
