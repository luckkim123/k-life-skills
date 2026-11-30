# kr-stay-search 실행 계획

설계: [kr-stay-search-design.md](kr-stay-search-design.md) — 2026-11-30 승인. 브랜치 `kr-stay-search`(worktree `~/k-life-skills-stay`). main 은 다른 세션이 쓰고 있어 건드리지 않는다.

| 과제 | 내용 | 시험 | 맡는 이 | 상태 |
|:--|:--|:--|:--|:--|
| T1 | `plugins/k-life/skills/kr-stay-search/scripts/stay_search.py` (search · detail · geocode · table · `--self-test`) | `--self-test` 가 네트워크 없이 통과: 침대 판별(붙여 쓴 · 띄어 쓴 · `+` · `및` · 소파 · 요이불 · 큰 침대 2 개 · 트리플/패밀리/3인실 낱말), `도보` 요금 표시, 지역 밖 주소 거름, 직선거리, 위젯 목록 파싱, 429 재시도 경로(가짜 opener), 1 인당 가격 | 새 구현자 A | 완료 |
| T1 | 같은 과제의 `SKILL.md` — 설계의 함정 표를 단계별 규칙으로, kr-rent-search 와 같은 문체 · 꼴 | 실제 조회 한 번: search → detail → geocode → table 이 표를 낸다(조회 조건은 기록하지 않는다) | 새 구현자 A | 완료 |
| R1 | 명세 준수 검토 — 설계의 규칙 하나하나가 스크립트나 SKILL.md 의 어디에 있나 | 빠진 규칙 목록 | 검토자 (A 아님) | 완료 |
| R2 | 코드 품질 검토 — 표준 라이브러리만, 오류 처리, 재실행 건너뛰기, self-test 의 실효성 | 지적 목록 | 다른 검토자 (A 아님) | 완료 |
| F1 | R1 · R2 지적 고침 | `--self-test` 다시 통과 | 구현자 A | 완료 |
| T2 | 판 올림: `plugin.json` 0.2.0, `marketplace.json` · `plugin.json` 설명 · 낱말, README(스킬 표 · 나가는 곳 · 시험), `cockpit/recommend.json`, `cockpit/checklist-row.md`, `CHANGELOG.md` 새로 | 두 스킬의 `--self-test` 셋 모두 통과, JSON 둘이 `python3 -m json.tool` 로 읽힘 | 새 구현자 B | 완료 |
| M | main 에 병합 | 운영자 승인 뒤 | 총괄 | 운영자 승인 대기 |
| T3 | 0.3.0 스킬 고침: SKILL.md 에 여기어때 확인 단계 · 모텔 규칙, `stay_search.py` 표의 입실 칸(`ratePlan.checkInTime`) | `--self-test` 통과(입실 있음 · 없음 시험), 3.9 문법 파싱 | 구현자 C | 완료 |
| T4 | 0.3.0 판 올림: `plugin.json` · `marketplace.json` · README · `cockpit/recommend.json` · `CHANGELOG.md` | 스킬 셋의 `--self-test`, JSON 셋이 `python3 -m json.tool` 로 읽힘 | 구현자 C | 완료 |
| R3 | 0.3.0 명세 준수 검토 — 설계 "0.3.0 고침" 의 규칙이 SKILL.md · 스크립트 어디에 있나 | 빠진 규칙 목록 | 검토자 (C 아님) | 완료 — 고칠 것 없음 |
| R4 | 0.3.0 코드 품질 검토 | 지적 목록 | 다른 검토자 (C 아님) | 완료 — 시험 두 곳 고침 |
| M3 | 0.3.0 을 main 에 병합 | 운영자 승인 뒤 | 총괄 | 운영자 승인 대기 |

커밋은 총괄이 검토를 통과한 뒤 브랜치에 만든다. 메시지 꼴은 main 의 것(`kr-stay-search: …`)을 따른다.
