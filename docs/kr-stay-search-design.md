# kr-stay-search 설계 — 국내 숙소 찾기

상태: 초안 (2026-11-30). 합의 전에는 코드를 쓰지 않는다.

## 목적

한국 생활에 쓰기 쉬운 스킬을 이 저장소에 모으고 cockpit 사용자에게도 추천할 수 있게 한다. 숙소 찾기는 `k-life` 플러그인의 두 번째 스킬로 넣는다.

## 무엇을 하나

여행 · 출장 날짜, 인원, 차 여부(주차), 저녁에 돌아다닐 곳을 받아 국내 숙소 후보를 모은다. 실제로 그 인원이 잘 수 있는 객실만 남기고, 방 1박 가격과 1인당 가격, 방문지까지 거리, 주차 조건을 한 표로 만든다. 예약 · 결제 · 숙소 연락은 하지 않는다.

이 스킬은 실제 국내 숙소 조사에서 나왔다. 그때 부딪힌 함정을 규칙으로 넣는다.

## 자리

`plugins/k-life/skills/kr-stay-search/` — `kr-rent-search` 와 같은 꼴: `SKILL.md` + `scripts/stay_search.py`(표준 라이브러리만, `--self-test`). 새 플러그인을 만들지 않고 `k-life` 플러그인의 두 번째 스킬이 된다.

## 데이터 출처

| 출처 | 무엇 | 키 | 왜 |
|:--|:--|:--|:--|
| MyRealTrip 공식 MCP `https://mcp-servers.myrealtrip.com/mcp` (Streamable HTTP) | `searchStays`(지역 · 날짜 · 인원 · `services:["PARKING"]` · 가격 상한 · 숙소 유형) → `getStayDetail`(객실별 세금 포함가 · 침대 구성 · 무료 취소 · 좌표) | 없음 | 날짜 · 인원 · 주차 조건으로 지금 가격을 주는 공개 출처가 이것 하나였다. 야놀자 · 여기어때는 공개 API 가 없다 |
| k-skill-proxy `/v1/kakao-map/search/keyword` | 방문지 이름 → 좌표 | 없음 | 저장소가 이미 `actual_rent.py` 에서 같은 프록시를 쓴다. 장소 이름만 나간다 |

스크립트는 MCP 서버를 Claude Code 에 등록하지 않아도 돈다(엔드포인트를 HTTP 로 직접 부른다). 실행할 때 원격에서 코드를 받지 않는다.

## 오늘 겪은 함정 → 규칙

| 겪은 것 | 규칙 |
|:--|:--|
| `getStayDetail` 의 객실 속성 `성인 N명` 이 더블 1 개짜리 방에도 붙었다 — 검색 인원을 되돌려 주는 값이다 | 수용 판정은 침대 구성으로 한다(트리플 · 패밀리 · 3인실 낱말, 침대 두 종류 이상, 큰 침대 2 개). 소파 · 요이불만으로는 통과시키지 않고 "확인" 으로 둔다 |
| 침대 판별 정규식이 `더블 침대 1개 및 싱글 침대 1개`(띄어 쓴 꼴)를 놓쳐 더 싼 방을 빠뜨렸다 | 판별은 "침대 칸에 구분자(`+` · `및` · `,`)가 있나" 같은 단순 규칙으로 하고, 띄어쓰기 변형을 self-test 에 넣는다 |
| `searchStays` 의 「원/박」 은 요약값이고 3 인 객실 값이 아니다 | 가격은 `getStayDetail` 의 `priceDescription`(세금 포함, 방 하나 1 박)만 쓴다. 1 인당 = 방 가격 ÷ 인원, 표에 둘 다 |
| 서울 역 이름 키워드에 인천 · 가평 · 보령 숙소가 섞였다 | 주소가 사용자가 말한 시 · 도로 시작하지 않으면 버리고, 버린 수를 보고에 적는다 |
| 연속 호출에 HTTP 429 | 차례로 부르고 `Retry-After` 를 따른다(없으면 20 초), 네 번째에 멈춘다 |
| 같은 숙소의 `도보 전용` · `도보전용` 요금은 주차가 안 된다. "도보로 예약 후 차량 방문 시 주차 불가" 인 곳이 있다 | 객실 이름에 `도보` 가 든 요금은 차 있는 사용자에게서 뺀다. 예약 때 차량 옵션을 고르라고 확인 항목에 적는다 |
| 주차 요금 · 대수는 MCP 응답에 없다(`amenities` 빈 배열). 출처끼리 어긋난 적이 있다(공식 FAQ 무료 발렛 대 예약 사이트 4 만 원) | 상위 후보만 웹에서 주차 조건을 찾고, 못 찾으면 "확인 못 함", 어긋나면 둘 다 적는다. 통과로 치지 않는다 |
| 매진 숙소가 검색 목록에 섞인다 | `soldOut` · `noRoomsAvailable` 이면 "매진" 줄로 따로 모은다 |
| 방 1박 가격을 1인당 가격으로 잘못 읽기 쉽다 | 표 머리에 "방 하나 1 박, 세금 포함" 을 적고 1 인당 칸을 둔다 |
| 문 닫는 시각을 확인하지 않은 곳이 저녁 일정에 들어가기 쉽다 | 저녁 방문지 가운데 문 닫는 시각이 있는 곳(백화점 등)은 확인 항목으로 올린다 |
| 저녁에 술을 마시면 차로 돌아올 수 없다 | 사용자가 저녁에 술을 마신다고 하면, 마지막 방문지에서 걸어서 돌아올 수 있는 숙소를 표에서 표시한다(직선거리 기준, 추정이라고 적는다) |
| 한 출처만 조회했다 | 보고에 "MyRealTrip 만 조회, 야놀자 · 여기어때는 조회 안 함" 을 적는다 |

## 스크립트 `stay_search.py`

```
python3 stay_search.py search --keywords 해운대역,서면역 --check-in 2026-06-10 --check-out 2026-06-12 \
    --adults 2 [--children 0] [--parking] [--max-price 120000] [--types HOTELS,MOTELS,HOSTELS,BNB_V2] \
    [--region 부산] --out stays.json
python3 stay_search.py detail --in stays.json [--top 15] --out rooms.json   # 인원은 stays.json 에 든 값
python3 stay_search.py geocode --places "해운대해수욕장,서면역" --out points.json
python3 stay_search.py table --in rooms.json [--points points.json] [--walk-from 해운대해수욕장] [--car] > table.md
python3 stay_search.py --self-test
```

- `search`: 키워드마다 `searchStays`, gid 로 합치고 키워드를 붙인다. 지역 밖 주소는 `detail` 에서 거른다(목록에는 주소가 없다).
- `detail`: gid 마다 `getStayDetail` 한 번. 객실을 수용(통과 · 확인 · 불가) · 도보 전용 · 무료 취소로 나누고, 객실 · 가격을 담는다. 직선거리는 좌표가 geocode 뒤에 오므로 `table --points` 에서 계산한다.
- `geocode`: 프록시로 장소 이름 → 좌표, 첫 결과의 이름을 같이 적어 사람이 맞는지 본다.
- `table`: 마크다운 표(숙소 · 객실 · 방 1 박 · 1 인당 · 무료 취소 · 방문지별 거리 · 평점 · 예약 링크) + 매진 · 지역 밖 · 수용 미달 목록. 주차 칸은 비워 두고 "확인 필요" 를 넣는다 — 스크립트가 아는 사실이 아니기 때문이다.
- 결과는 단계마다 파일로 남기고, 다시 돌리면 끝난 gid 는 건너뛴다.
- 예약 링크 꼴: `https://accommodation.myrealtrip.com/union/products/<gid>?checkIn=…&checkOut=…`(검색 응답에서 본 꼴).

## 하지 않는 것

예약 · 결제 · 숙소 연락 · 로그인. 야놀자 · 여기어때 긁기(비공식 · 약관). 가격 · 재고의 보증(조회 시각을 표 머리에 적는다).

## 함께 바꾸는 파일

README(스킬 표 · 나가는 곳 · 시험), `plugin.json` · `marketplace.json`(설명 · 낱말 · 판 0.2.0), `cockpit/recommend.json`(note · why · locks · sends · risk), `cockpit/checklist-row.md`(스킬 행), `CHANGELOG.md`(새로 만든다).

## 정할 것

| 물음 | 제안 | 대안 |
|:--|:--|:--|
| 스킬 이름 | `kr-stay-search` (기존 `kr-rent-search` 와 짝) | `kr-lodging-search` |
| 방문지 좌표 | 스크립트의 `geocode`(k-skill-proxy, 키 없음) | 사용자가 좌표를 직접 주게 하고 프록시를 안 씀 |
| 판 | 0.2.0 (스킬 추가) | — |
| 주차 조건 조사 | SKILL.md 가 웹 검색으로 상위 후보만 확인하게 하고 스크립트는 하지 않음 | 스크립트가 여기어때 페이지를 긁음 (비공식이라 권하지 않음) |
