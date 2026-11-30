# k-life-skills

한국에서 사는 데 필요한 일을 Claude Code 로 하는 스킬 모음이다. 스킬은 둘이다. **출근용 월세 집 찾기**는 직방 · 당근 · 다방 매물을 모으고, 국토부 실거래 월세와 견주고, 회사까지 대중교통 시간과 교통비를 재서, 사람이 사진만 보고 고를 수 있는 표를 만든다. **국내 숙소 찾기**는 날짜 · 인원 · 주차에 맞는 객실만 남겨, 방 1박 가격과 1인당 가격, 방문지까지 거리를 한 표로 만든다.

실제 집 찾기(서울 출근, 수도권 여러 역)를 하면서 부딪힌 함정을 규칙으로 넣었다. 미끼 매물, 근린생활시설 건물, 동명 역, 빨리 내려가는 매물, ODsay 한도와 IP 제한, GTX 교통비 같은 것들이다. 숙소 쪽은 실제 국내 숙소 조사에서 나온 함정(침대 구성과 인원, 도보 전용 요금, 다른 지역 숙소가 섞이는 검색)을 넣었다.

## 스킬

| 스킬 | 하는 일 | 부르는 말 예 |
|:--|:--|:--|
| `k-life:kr-rent-search` | 매물 검색 → 상세로 거르기 → 실거래 대조 → 통근 · 교통비 → 표 | "회사까지 한 시간 안 월세 집 찾아줘", "보증금 1천에 월 50 이하 원룸", "경기도 쪽도 볼까" |
| `k-life:kr-stay-search` | 숙소 검색 → 객실 상세로 수용 · 가격 거르기 → 방문지 거리 → 표 → (브라우저 도구가 있으면) 여기어때 가격 · 모텔 규칙 확인 | "부산 해운대 근처 2명 1박 숙소, 차 가져감", "주차 되는 모텔도 볼까" |

## 설치

```bash
claude plugin marketplace add luckkim123/k-life-skills
claude plugin install k-life@k-life-skills
```

함께 쓰는 것:

- **jibsa** CLI (매물): `uv tool install jibsa`. 비공식 API 라 언제든 깨질 수 있고 개인 조회로만 쓴다. 많이 부르면 IP 가 잠시 막힌다.
- **ODsay** API 키 (통근, 선택): `ODSAY_API_KEY` 환경 변수나 `~/.config/k-skill/secrets.env` 의 `ODSAY_API_KEY=` 줄. 키는 등록한 공인 IP 에서만 된다. 없으면 통근은 "추정" 으로 표시된다.
- **kr-stay-search** 는 키도 별도 CLI 도 필요 없다. 마이리얼트립 공개 MCP 주소(`https://mcp-servers.myrealtrip.com/mcp`)를 HTTP 로 직접 부른다. Claude Code 에 그 MCP 서버를 등록해도 되지만 하지 않아도 된다.
- Python 3 표준 라이브러리와 `curl`. 다른 패키지는 필요 없다.

## 나가는 곳

| 스크립트 · 도구 | 보내는 것 | 받는 곳 |
|:--|:--|:--|
| jibsa | 동 · 역 이름, 가격 조건 | 각 부동산 사이트(직방 · 당근 · 다방 · 네이버) |
| `scripts/actual_rent.py` | 지역 이름, 법정동 코드, 연월 | k-skill-proxy.nomadamas.org → 국토교통부 실거래 API |
| `scripts/commute_odsay.py` | 출발 · 도착 좌표, API 키 | api.odsay.com |
| `scripts/stay_search.py search` · `detail` | 검색어 · 날짜 · 인원 · 필터, 숙소 id | mcp-servers.myrealtrip.com |
| `scripts/stay_search.py geocode` | 방문지 이름 | k-skill-proxy.nomadamas.org → 카카오 로컬 |
| 브라우저(에이전트의 브라우저 도구) | 검색어 · 날짜 · 인원 | www.yeogi.com — 브라우저 도구가 있을 때만 |

사용자 이름 · 연락처 · 집 주소를 보내지 않는다. 훅 · 텔레메트리가 없고, 실행할 때 원격에서 코드를 받아 돌리지 않는다(스크립트는 이 저장소에 고정된 판).

## 하지 않는 것

중개사 연락, 방문 예약, 계약, 결제, 등기부 열람은 하지 않는다. 사진으로 보는 관리 상태는 사람이 판단한다. 숙소 예약 · 결제 · 숙소 연락도 하지 않고, 스크립트는 어떤 사이트도 긁지 않는다. 여기어때는 에이전트에게 브라우저 도구가 있을 때만 검색 3 ~ 4 쪽 · 상세 8 쪽 안쪽을 사람이 보듯 읽고(로그인 · 쿠폰 · 예약 없음, 차단되면 멈춤), 야놀자는 조회하지 않는다.

## cockpit 과 함께 쓰기

[agentic-cockpit](https://github.com/luckkim123/agentic-cockpit) 과 같이 쓰도록 맞췄다.

- 훅 · 텔레메트리 · 실행 중 원격 코드가 없어, cockpit 이 여는 노드에서 꺼 둘(`launchOff`) 까닭이 없다.
- 스킬 `description` 은 짧게, 한국어 · 영어 부르는 말을 앞에 둔다. 스킬이 많을 때 호스트가 설명을 잘라도 맞출 낱말이 남게 하려는 것이다.
- `.cockpit/` 이 있는 프로젝트에서는 집 찾기 기준을 `cockpit record --kind note` 로 남기고, 산출 파일 자리는 그 프로젝트의 `STRUCTURE.md` 를 따른다.
- cockpit 의 추천 목록(`docs/references/repos.json`)에 넣을 행과 체크리스트 행은 [`cockpit/`](cockpit/) 에 있다.

## 시험

```bash
python3 plugins/k-life/skills/kr-rent-search/scripts/actual_rent.py --self-test
python3 plugins/k-life/skills/kr-rent-search/scripts/commute_odsay.py --self-test
python3 plugins/k-life/skills/kr-stay-search/scripts/stay_search.py --self-test
```

## 라이선스

MIT. jibsa(MIT, Rukkakka/jibsa)와 k-skill-proxy(MIT, NomaDamas/k-skill)는 각자의 라이선스와 약관을 따른다.
