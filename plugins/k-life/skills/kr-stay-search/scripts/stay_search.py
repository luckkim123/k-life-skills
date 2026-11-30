#!/usr/bin/env python3
"""국내 숙소 후보를 모아 "방 하나 1박, 세금 포함" 표로 만든다. MyRealTrip 공식 MCP + k-skill-proxy. 표준 라이브러리만.

예 (단계마다 파일을 남기고, 다시 돌리면 끝난 것은 건너뛴다):
  python3 stay_search.py search --keywords 해운대역,서면역 --check-in 2026-06-10 --check-out 2026-06-12 \\
      --adults 2 --parking --region 부산 --out stays.json
  python3 stay_search.py detail --in stays.json --top 8 --out rooms.json
  python3 stay_search.py geocode --places "해운대해수욕장,서면역" --out points.json
  python3 stay_search.py table --in rooms.json --points points.json --car --walk-from 해운대해수욕장 > table.md
  python3 stay_search.py --self-test

MCP 서버를 Claude Code 에 등록하지 않아도 된다(https://mcp-servers.myrealtrip.com/mcp 를 HTTP 로 직접 부른다). 호출은 차례로만 한다.
나가는 곳: MCP 서버(지역 · 날짜 · 인원 · 숙소 id), k-skill-proxy(방문지 이름). 사용자 이름 · 연락처는 보내지 않는다.

겪은 것:
- 객실 속성 "성인 N명" 은 검색한 인원을 되돌려 주는 값이다(더블 1 개짜리에도 붙는다). 수용 판정에 쓰지 않는다.
  침대 구성 · 객실 이름으로 잠잘 수 있는 사람 수를 센다: 큰 침대(킹 · 퀸 · 더블) 2, 싱글 1(세미더블은 보수적으로 1),
  소파 · 요이불 · 이부자리는 세지 않고 "확인". `더블 침대 1개 및 싱글 침대 1개`(띄어 쓴 꼴)와 `싱글침대 1개,퀸침대 1개`를 같게 읽는다.
  침대 낱말은 앞에 한글이 붙으면 세지 않는다(바이킹 -> 킹 아님, 더블 12층 -> 침대 수 아님).
- searchStays 의 "원/박" 은 요약값이다. 가격은 getStayDetail 의 priceDescription("세금포함 217,328원/박", 방 하나 1박)만 쓴다.
  totalPrice 는 여러 박이면 숙박 전체라서 쓰지 않는다.
- 키워드 검색에 다른 지역 숙소가 섞인다(서울 역 이름 -> 인천 · 보령 숙소). 주소가 --region 으로 시작하지 않으면 버리고 센다.
  주소는 한글("서울특별시 강남구 ...")과 영문("..., Gangnam-gu, Seoul, ...", "SEÚL")이 섞여 온다.
- 연속 호출에 HTTP 429. Retry-After(없으면 20 초, 0-120 초로 자른다)만큼 쉬고 같은 호출을 다시, 4 번째에 멈춘다. 5xx · 연결 오류는 두 번 더 해 본다.
- 객실 이름에 `도보 전용` 이 든 요금은 주차가 안 된다. 차가 있으면(--car) 뺀다. 예약할 때 차량 옵션을 확인한다.
- 주차 요금 · 대수는 MCP 응답에 없다(amenities 가 빈 배열). 표의 주차 칸은 "확인 필요" 로 남긴다.
- 거리는 직선거리(haversine)다. 걸어서 가는 길이 아니다. 좌표는 geocode 뒤에 오므로 table --points 에서 계산한다.
- detail 은 목록 가격이 낮은 숙소부터 부르고 호출을 --top 의 3 배로 막는다. 지역 밖 · 매진도 호출을 쓰므로 --top 보다 적게 채워질 수 있다.
"""
import argparse
import datetime
import json
import math
import os
import pathlib
import re
import socket
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

MCP_URL = 'https://mcp-servers.myrealtrip.com/mcp'
PROXY = 'https://k-skill-proxy.nomadamas.org/v1/kakao-map/search/keyword'
LINK = 'https://accommodation.myrealtrip.com/union/products/{gid}?checkIn={ci}&checkOut={co}'
HDR = {'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream'}
ATTEMPTS = 4        # 429: 이만큼 시도
SOFT_RETRIES = 2    # 5xx · 연결 오류: 이만큼 다시
DEFAULT_WAIT = 20


def now():
    return time.strftime('%Y-%m-%d %H:%M')


# ---------- HTTP (opener 를 주입할 수 있다: 시험에서 네트워크 없이 재시도 경로를 돌린다) ----------

def _close(e):
    try:
        e.close()
    except Exception:
        pass


def http(req, opener=None, sleep=time.sleep, timeout=60):
    """req 를 보낸다. 429 는 Retry-After(0-120 초) 만큼 쉬고 ATTEMPTS 번째에 예외, 5xx · 연결 오류는 SOFT_RETRIES 번 다시."""
    opener = opener or urllib.request.urlopen
    soft = 0
    for attempt in range(ATTEMPTS):
        try:
            return opener(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < ATTEMPTS - 1:
                try:
                    wait = max(0, min(120, int(e.headers.get('Retry-After') or DEFAULT_WAIT)))
                except (TypeError, ValueError):
                    wait = DEFAULT_WAIT
            elif e.code >= 500 and soft < SOFT_RETRIES:
                wait, soft = 2 ** (soft + 1), soft + 1
            else:
                raise
            _close(e)
        except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError) as e:
            if soft >= SOFT_RETRIES:
                raise
            wait, soft = 2 ** (soft + 1), soft + 1
        print(f'  재시도 - {wait} 초 쉬고 다시', file=sys.stderr)
        sleep(wait)
    raise RuntimeError('재시도 횟수 초과')


def parse_body(raw, ctype, want_id):
    """응답 본문(JSON 또는 SSE)에서 want_id 에 답하는 메시지를 고른다. 이벤트의 여러 data: 줄은 이어 붙인다."""
    if not raw.strip():
        return None
    if 'event-stream' in ctype:
        msgs = []
        for ev in re.split(r'\n\s*\n', raw.replace('\r\n', '\n')):
            data = '\n'.join(ln[5:][1:] if ln[5:].startswith(' ') else ln[5:] for ln in ev.split('\n') if ln.startswith('data:'))
            if data.strip():
                try:
                    msgs.append(json.loads(data))
                except ValueError:
                    pass
    else:
        v = json.loads(raw)
        msgs = v if isinstance(v, list) else [v]
    msgs = [m for m in msgs if isinstance(m, dict)]
    for m in msgs:
        if m.get('id') == want_id:
            return m
    answers = [m for m in msgs if 'result' in m or 'error' in m]
    return (answers or msgs or [None])[-1]


class Mcp:
    """Streamable-HTTP MCP 클라이언트 (initialize -> notifications/initialized -> tools/call)."""

    def __init__(self, opener=None, sleep=time.sleep):
        self.opener, self.sleep, self.sid, self.started, self.n = opener, sleep, None, False, 0

    def _post(self, body, want_id=None):
        h = dict(HDR)
        if self.sid:
            h['Mcp-Session-Id'] = self.sid
        req = urllib.request.Request(MCP_URL, data=json.dumps(body).encode(), headers=h, method='POST')
        with http(req, self.opener, self.sleep) as r:
            self.sid = r.headers.get('Mcp-Session-Id') or self.sid
            raw = r.read().decode('utf-8', 'replace')
            ctype = r.headers.get('Content-Type', '')
        return parse_body(raw, ctype, want_id)

    def start(self):
        self.sid = None
        self._post({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {
            'protocolVersion': '2025-03-26', 'capabilities': {}, 'clientInfo': {'name': 'kr-stay-search', 'version': '0.1'}}}, 1)
        self._post({'jsonrpc': '2.0', 'method': 'notifications/initialized'})
        self.started = True  # 서버가 세션 id 를 안 줘도(상태 없는 서버) 다시 initialize 하지 않는다

    def tool(self, name, args):
        """도구를 부르고 content 텍스트를 JSON 으로 읽은 첫 dict 를 돌려준다. isError · 본문 없음은 예외."""
        if not self.started:
            self.start()
        self.n += 1
        rid = 10 + self.n
        body = {'jsonrpc': '2.0', 'id': rid, 'method': 'tools/call', 'params': {'name': name, 'arguments': args}}
        try:
            res = self._post(body, rid)
        except urllib.error.HTTPError as e:
            if e.code not in (400, 404) or not self.sid:
                raise
            _close(e)
            print('  세션이 끊긴 듯 - 다시 initialize', file=sys.stderr)
            self.start()
            res = self._post(body, rid)
        if res is None or 'error' in res:
            raise RuntimeError(f'{name}: {json.dumps(res, ensure_ascii=False)[:300]}')
        out = res.get('result') or {}
        texts = [c.get('text', '') for c in out.get('content', []) if isinstance(c, dict)]
        if out.get('isError'):
            raise RuntimeError(f'{name}: 도구 오류 {" ".join(texts)[:300]}')
        for t in texts:
            try:
                v = json.loads(t)
            except ValueError:
                continue
            if isinstance(v, dict):
                return v
        raise RuntimeError(f'{name}: JSON 객체 본문 없음 {" ".join(texts)[:200]}')


# ---------- 순수 함수: 파싱 · 판정 · 거리 ----------

def _walk(node, texts, urls):
    if isinstance(node, dict):
        if node.get('type') == 'Text' and isinstance(node.get('value'), str):
            texts.append(node['value'])
        for k, v in node.items():
            if k == 'url' and isinstance(v, str):
                urls.append(v)
            _walk(v, texts, urls)
    elif isinstance(node, list):
        for v in node:
            _walk(v, texts, urls)


def parse_widget(doc):
    """searchStays 응답(위젯 JSON) -> [{gid, name, rating, list_price}]. 목록 가격은 요약값이다."""
    out = []
    for item in (doc.get('widget') or {}).get('children', []):
        texts, urls = [], []
        _walk(item, texts, urls)
        gid = next((m.group(1) for m in (re.search(r'/products/(\d+)', u) for u in urls) if m), None)
        texts = [t.strip() for t in texts if t.strip()]
        if not gid or not texts:
            continue
        price = next((t for t in texts if re.search(r'\d[\d,]*\s*원\s*/\s*박', t)), None)
        out.append(dict(gid=gid, name=texts[0], rating=next((t for t in texts if t.startswith('⭐')), ''),
                        list_price=price))
    return out


def won(text):
    m = re.search(r'(\d[\d,]*)\s*원', text or '')
    if not m:
        return None
    try:
        return int(m.group(1).replace(',', ''))
    except ValueError:
        return None


# 침대 종류 -> 잠잘 수 있는 사람 수. 세미더블은 보수적으로 1.
BED_CAP = {'슈퍼킹': 2, '킹': 2, '퀸': 2, '더블': 2, '세미더블': 1, '슈퍼싱글': 1, '싱글': 1, '벙크': 1}
# 낱말 앞에 한글이 붙으면 세지 않는다(바이킹의 킹). 개수 뒤에 숫자나 '층'이 이어지면 개수가 아니다(더블 12층).
_BED = r'(?<![가-힣])(슈퍼\s*킹|세미\s*더블|슈퍼\s*싱글|킹|퀸|더블|싱글|벙크)\s*(?:사이즈)?\s*(?:침대|베드)?\s*'
BED_STRICT = re.compile(_BED + r'(\d+)(?![\d층])\s*개?')    # 침대 칸: 개수가 있어야 센다
BED_LOOSE = re.compile(_BED + r'(?:(\d+)(?![\d층])|(?!\s*\d))\s*개?')  # 이름에서 읽을 때: 개수가 없으면 1
EXTRA = re.compile(r'소파|쇼파|요이불|이부자리|간이|엑스트라|추가\s*침대|sofa', re.I)
NAME_FAMILY = re.compile(r'패밀리|family', re.I)
NAME_TRIPLE = re.compile(r'트리플|triple|3\s*인실', re.I)
NAME_NSEAT = re.compile(r'(\d+)\s*인실')


def bed_capacity(text, strict):
    total = 0
    for m in (BED_STRICT if strict else BED_LOOSE).finditer(text or ''):
        kind = re.sub(r'\s+', '', m.group(1))
        total += BED_CAP[kind] * int(m.group(2) or 1)
    return total


def classify_room(name, beds, adults):
    """-> ('pass'|'check'|'no', 이유). 속성 '성인 N명' 은 검색 인원의 되돌림이라 쓰지 않는다.

    1. 이름에 패밀리 -> 침대 정보가 없거나 충분하면 통과, 모자라면 '확인'. 트리플 · 3인실 -> 3 명, N인실 -> N 명.
    2. 침대 칸이 있으면 그것으로, 비었으면 이름의 침대 낱말로 잠잘 수 있는 수를 센다(큰 침대 2, 싱글 1).
    3. 수 >= 인원 -> 통과. 소파 · 요이불 등이 끼었거나 침대 정보가 없거나 `또는` 이면 '확인'. 그 밖은 '불가'.
    """
    name, beds = name or '', (beds or '').strip()
    if re.search(r'도미토리|dorm', name, re.I):
        return 'check', '도미토리(타인과 같은 방일 수 있음)'
    cap_name = 3 if NAME_TRIPLE.search(name) else 0
    m = NAME_NSEAT.search(name)
    if m:
        cap_name = max(cap_name, int(m.group(1)))
    if beds and re.search(r'또는|\bor\b', beds, re.I):
        return ('pass', '이름의 인원') if cap_name >= adults else ('check', '침대가 또는 으로 갈림')
    src = beds or name
    cap = max(bed_capacity(src, bool(beds)), cap_name)
    if NAME_FAMILY.search(name):  # 패밀리라 해도 침대 칸이 모자라면(싱글 2개) 통과시키지 않는다
        return ('pass', '이름에 패밀리') if cap >= adults or cap == 0 else ('check', f'패밀리인데 침대 {cap}명')
    extra = bool(EXTRA.search(src)) and '없음' not in src
    if cap >= adults:
        return 'pass', f'수용 {cap}명'
    if extra:
        return 'check', f'침대 {cap}명 + 소파·요이불 등'
    if cap == 0:
        return 'check', '침대 정보 없음'
    return 'no', f'침대 {cap}명 < {adults}명'


def is_walkin(room_name):
    return '도보' in (room_name or '')


# 지역 말: 한글은 주소 앞머리, 영문(악센트 제거 · 소문자)은 쉼표로 나눈 조각 전체(또는 "<말> " 로 시작).
# 영문은 광역시를 "gwangju" 로만 받는다 — 경기 광주시("Gwangju-si")를 받지 않으려고 "-" 꼴은 받지 않는다.
REGIONS = {
    '서울': ['서울', 'seoul', 'seul'], '부산': ['부산', 'busan'], '대구': ['대구', 'daegu'], '인천': ['인천', 'incheon'],
    '광주': ['광주', 'gwangju'], '대전': ['대전', 'daejeon'], '울산': ['울산', 'ulsan'], '세종': ['세종', 'sejong'],
    '경기': ['경기', 'gyeonggi', 'gyeonggi-do'], '강원': ['강원', 'gangwon', 'gangwon-do', 'gangwon-teukbyeoljachido'],
    '충북': ['충청북', '충북', 'chungcheongbuk-do', 'chungbuk'], '충남': ['충청남', '충남', 'chungcheongnam-do', 'chungnam'],
    '전북': ['전라북', '전북', 'jeonbuk', 'jeollabuk-do', 'jeonbuk-teukbyeoljachido'],
    '전남': ['전라남', '전남', 'jeonnam', 'jeollanam-do'], '경북': ['경상북', '경북', 'gyeongsangbuk-do', 'gyeongbuk'],
    '경남': ['경상남', '경남', 'gyeongsangnam-do', 'gyeongnam'], '제주': ['제주', 'jeju', 'jeju-do'],
}


def _ascii(s):
    return ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn').lower()


def _strip_prefix(addr):
    """주소 앞의 우편번호 (06173) · 06173 · 한국 · 대한민국 을 걷는다."""
    addr = addr.strip()
    while True:
        new = re.sub(r'^(?:\(?\d{4,6}\)?|대한민국|한국)[\s,]*', '', addr)
        if new == addr:
            return addr
        addr = new


def region_ok(address, region):
    """주소가 region 안인가. 주소가 비면 True(판단 못 함). 모르는 지역 말은 주소 안에 들어 있나로 본다."""
    if not region or not (address or '').strip():
        return True
    key = next((k for k, al in REGIONS.items() if region.startswith(k) or
                any(region.startswith(a) for a in al if re.search(r'[가-힣]', a))), None)
    addr = _strip_prefix(address)
    if key is None:
        return region in address or _ascii(region) in _ascii(address)
    for a in REGIONS[key]:
        if re.search(r'[가-힣]', a):
            if addr.startswith(a):
                return True
        else:
            for part in (p.strip() for p in _ascii(address).split(',')):
                if part == a or part.startswith(a + ' '):
                    return True
    return False


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(a))


def per_person(price, adults):
    return int(round(price / max(adults, 1)))


# ---------- 파일 · 검사 ----------

def load(path):
    p = pathlib.Path(path)
    return json.loads(p.read_text(encoding='utf-8')) if p.exists() else None


def save(path, obj):
    """임시 파일에 쓰고 바꿔치기 — 도중에 멈춰도 이어 받던 파일이 깨지지 않는다."""
    tmp = str(path) + '.tmp'
    pathlib.Path(tmp).write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(tmp, path)


def need(data, keys, path, step):
    """입력 파일이 그 단계의 것인지 최상위 키로 확인한다."""
    if not isinstance(data, dict) or any(k not in data for k in keys):
        sys.exit(f'{path} 은 {step} 이(가) 읽는 파일이 아니다(필요한 키: {", ".join(keys)}). 단계 순서를 확인한다.')
    return data


def check_args(a):
    out = getattr(a, 'out', None)
    if out and not pathlib.Path(out).resolve().parent.is_dir():
        sys.exit(f'--out 의 폴더가 없다: {pathlib.Path(out).parent}')
    inp = getattr(a, 'inp', None)
    if inp and out and pathlib.Path(inp).resolve() == pathlib.Path(out).resolve():
        sys.exit('--in 과 --out 이 같은 파일이다')
    if a.cmd == 'search':
        if a.adults < 1 or a.children < 0:
            sys.exit('--adults 는 1 이상')
        try:
            ci = datetime.datetime.strptime(a.check_in, '%Y-%m-%d')
            co = datetime.datetime.strptime(a.check_out, '%Y-%m-%d')
        except ValueError:
            sys.exit('날짜는 YYYY-MM-DD')
        if co <= ci:
            sys.exit('--check-out 은 --check-in 보다 뒤여야 한다')


# ---------- 단계: search / detail / geocode / table ----------

def cmd_search(a, mcp):
    meta = dict(check_in=a.check_in, check_out=a.check_out, adults=a.adults, children=a.children, parking=a.parking,
                region=a.region, max_price=a.max_price, types=a.types)
    data = load(a.out) or dict(meta=meta, keywords_done=[], fetched={}, stays=[])
    need(data, ('meta', 'keywords_done', 'stays'), a.out, 'search')
    if data['meta'] != meta:
        sys.exit(f'{a.out} 은 다른 조건의 결과다. 다른 --out 을 쓰거나 지운다.')
    data.setdefault('fetched', {})
    by_gid = {s['gid']: s for s in data['stays']}
    for kw in [k.strip() for k in a.keywords.split(',') if k.strip()]:
        if kw in data['keywords_done']:
            print(f'{kw}: 이미 함, 건너뜀', file=sys.stderr)
            continue
        args = {'keyword': kw, 'checkIn': a.check_in, 'checkOut': a.check_out, 'adultCount': a.adults,
                'isDomestic': True, 'size': a.size}
        if a.children:
            args['childCount'] = a.children
        if a.parking:
            args['services'] = ['PARKING']
        if a.max_price:
            args['maxPrice'] = a.max_price
        if a.types:
            args['stayTypes'] = a.types.split(',')
        doc = mcp.tool('searchStays', args)
        items = parse_widget(doc)
        if not items and 'widget' not in doc:
            print(f'{kw}: 경고 - 응답에 widget 이 없다({list(doc)[:5]}). 끝난 것으로 치지 않는다(다음 실행에서 다시).', file=sys.stderr)
            continue
        for it in items:
            s = by_gid.setdefault(it['gid'], dict(it, keywords=[]))
            if kw not in s['keywords']:
                s['keywords'].append(kw)
        data['keywords_done'].append(kw)
        data['fetched'][kw] = now()
        data['stays'] = list(by_gid.values())
        save(a.out, data)
        print(f'{kw}: {len(items)} 곳', file=sys.stderr)
    print(f'합계 {len(data["stays"])} 곳 -> {a.out}', file=sys.stderr)


def room_rows(detail):
    rows, seen = [], set()
    for r in detail.get('rooms') or []:
        rp = r.get('ratePlan') or {}
        price = won(rp.get('priceDescription'))  # 세금 포함, 방 하나 1박. totalPrice 는 쓰지 않는다
        attrs = [x.get('title', '') for x in r.get('attributes') or []]
        beds = next((t for t in attrs if BED_STRICT.search(t)), '')  # '침대 추가 불가' 같은 칸은 침대 구성이 아니다
        key = (r.get('roomName'), price)
        if key in seen or not price:
            continue
        seen.add(key)
        ci = re.match(r'\d{1,2}:\d{2}', str(rp.get('checkInTime') or ''))
        rows.append(dict(name=r.get('roomName', ''), beds=beds, price=price, status=rp.get('status'),
                         free_cancel=bool(r.get('isFreeCancellation')), checkin=ci.group(0) if ci else ''))
    return rows


def cmd_detail(a, mcp):
    src = need(load(a.inp), ('meta', 'stays', 'keywords_done'), a.inp, 'detail')
    m = src['meta']
    out = load(a.out) or dict(meta=m, stays=[], dropped_region=[], soldout=[], errors=[])
    need(out, ('meta', 'stays', 'dropped_region', 'soldout', 'errors'), a.out, 'detail')
    if out['meta'] != m:
        sys.exit(f'{a.out} 은 다른 조건의 결과다. 다른 --out 을 쓰거나 지운다.')
    done = {s['gid'] for k in ('stays', 'dropped_region', 'soldout') for s in out[k]}
    order = sorted(src['stays'], key=lambda s: (won(s.get('list_price')) is None, won(s.get('list_price')) or 0))
    calls, capped = 0, False
    for s in order:
        if s['gid'] in done:
            continue
        if len(out['stays']) >= a.top:
            break
        if calls >= a.top * 3:
            capped = True
            break
        calls += 1
        fetched = now()
        try:
            d = mcp.tool('getStayDetail', {'gid': int(s['gid']), 'checkIn': m['check_in'], 'checkOut': m['check_out'],
                                           'adultCount': m['adults']})
            p, loc = d.get('property') or {}, d.get('location') or {}
            name, addr = p.get('name') or s['name'], loc.get('address') or ''
            if not region_ok(addr, m.get('region')):
                out['dropped_region'].append(dict(gid=s['gid'], name=name, address=addr, fetched_at=fetched))
            elif (d.get('pricing') or {}).get('isSoldOut') or d.get('noRoomsAvailable'):
                out['soldout'].append(dict(gid=s['gid'], name=name, fetched_at=fetched))
            else:
                rows = room_rows(d)
                if not rows:  # 매진 표시도 없는데 가격 있는 객실이 없다 -> 조회 문제일 수 있으니 다음 실행에서 다시
                    raise RuntimeError('가격 있는 객실 없음(매진 표시 없음)')
                rooms = [r for r in rows if r['status'] in (None, 'ON_SALE')]
                if not rooms:
                    out['soldout'].append(dict(gid=s['gid'], name=name, fetched_at=fetched))
                else:
                    for r in rooms:
                        r['cap'], r['why'] = classify_room(r['name'], r['beds'], m['adults'])
                        r['walkin'] = is_walkin(r['name'])
                    out['stays'].append(dict(gid=s['gid'], name=name, grade=p.get('grade'), score=p.get('reviewScore'),
                                             reviews=p.get('reviewCount'), address=addr, lat=loc.get('latitude'),
                                             lon=loc.get('longitude'), fetched_at=fetched, rooms=rooms))
            out['errors'] = [x for x in out['errors'] if x['gid'] != s['gid']]
            print(f'{name}: {len(out["stays"])}/{a.top}', file=sys.stderr)
        except Exception as e:  # 한 곳 실패가 나머지를 막지 않는다. errors 는 다음 실행에서 다시 부른다
            out['errors'] = [x for x in out['errors'] if x['gid'] != s['gid']] + [
                dict(gid=s['gid'], name=s['name'], error=f'{type(e).__name__}: {e}'[:200])]
            print(f'{s["name"]}: 실패 {e}', file=sys.stderr)
        save(a.out, out)
    kept = len(out['stays'])
    out['cap_note'] = f'상세 {a.top}곳 중 {kept}곳만 채움: 호출 상한' if capped and kept < a.top else None
    if out['cap_note']:
        print(out['cap_note'], file=sys.stderr)
    save(a.out, out)
    print(f'숙소 {kept} · 지역 밖 {len(out["dropped_region"])} · 매진 {len(out["soldout"])} · 실패 {len(out["errors"])} -> {a.out}',
          file=sys.stderr)


def cmd_geocode(a, opener=None, sleep=time.sleep):
    """장소마다 따로 시도한다. 실패한 이름 목록을 돌려준다."""
    pts = load(a.out) or {}
    failed = []
    for q in [x.strip() for x in a.places.split(',') if x.strip()]:
        if q in pts:
            print(f'{q}: 이미 함 -> {pts[q]["place_name"]}', file=sys.stderr)
            continue
        try:
            req = urllib.request.Request(PROXY + '?' + urllib.parse.urlencode({'q': q, 'size': 1}),
                                         headers={'User-Agent': 'Mozilla/5.0'})
            with http(req, opener, sleep, timeout=30) as r:
                docs = (json.loads(r.read().decode('utf-8')) or {}).get('documents') or []
            if not docs:
                raise ValueError('결과 없음')
            d = docs[0]
            pts[q] = dict(place_name=d.get('place_name') or q, lat=float(d['y']), lon=float(d['x']),
                          road_address=d.get('road_address_name') or '')
        except Exception as e:
            failed.append(q)
            print(f'{q}: 실패 {type(e).__name__}: {e}', file=sys.stderr)
            continue
        print(f'{q} -> {pts[q]["place_name"]} ({pts[q]["road_address"]})  사람이 맞는지 본다', file=sys.stderr)
        save(a.out, pts)
    if failed:
        print('좌표를 못 찾은 곳: ' + ', '.join(failed), file=sys.stderr)
    return failed


def best_room(stay, adults, car):
    """통과 객실 중 최저가. car 면 도보 전용을 뺀다. -> (room|None, 도보 때문에 빠진 수)."""
    ok = [dict(r, cap=classify_room(r['name'], r['beds'], adults)[0]) for r in stay['rooms']]
    ok = [r for r in ok if r['cap'] == 'pass']
    walk = [r for r in ok if is_walkin(r['name'])] if car else []
    ok = [r for r in ok if r not in walk]
    return (min(ok, key=lambda r: r['price']) if ok else None), len(walk)


def cell(x):
    return re.sub(r'\s*\n\s*', ' ', str(x)).replace('|', '\\|')


def fetched_range(data):
    ts = sorted(x['fetched_at'] for k in ('stays', 'soldout', 'dropped_region') for x in data.get(k, []) if x.get('fetched_at'))
    if not ts:
        return '조회 시각 미상'
    return f'가격 조회 {ts[0]}' + (f' ~ {ts[-1]}' if ts[-1] != ts[0] else '')


def build_table(data, adults, car, points, walk_from, walk_km):
    m = data['meta']
    pn = list((points or {}).keys())
    head = ['숙소', '객실(침대)', '방 1박(세금포함)', '1인당', '무료취소', '입실'] + [f'{p}까지(직선)' for p in pn] + \
           ['평점', '주차', '예약 링크']
    rows, check_only, walk_only, no_cap = [], [], [], []
    for s in data['stays']:
        room, nwalk = best_room(s, adults, car)
        if room is None:
            checks = [r for r in s['rooms'] if classify_room(r['name'], r['beds'], adults)[0] == 'check'
                      and not (car and is_walkin(r['name']))]
            if nwalk:
                walk_only.append(s['name'])
            elif checks:
                c = min(checks, key=lambda r: r['price'])
                check_only.append(f'{s["name"]} - {c["name"]} ({c["beds"] or "침대 칸 없음"}) {c["price"]:,}원: {classify_room(c["name"], c["beds"], adults)[1]}')
            else:
                no_cap.append(s['name'])
            continue
        dist, near = [], None
        for p in pn:
            if s.get('lat') is None or s.get('lon') is None:
                dist.append('?')
                continue
            km = haversine_km(s['lat'], s['lon'], points[p]['lat'], points[p]['lon'])
            dist.append(f'{km:.1f} km')
            if walk_from and walk_from in p:
                near = km
        mark = ' (도보권 추정)' if near is not None and near <= walk_km else ''
        link = LINK.format(gid=s['gid'], ci=m['check_in'], co=m['check_out'])
        rows.append((room['price'], [cell(s['name'] + mark), cell(f'{room["name"]} ({room["beds"] or "-"})'),
                                     f'{room["price"]:,}원', f'{per_person(room["price"], adults):,}원',
                                     '가능' if room['free_cancel'] else '불가', room.get('checkin') or ''] + dist +
                     [f'{s["score"] or "-"} ({s["reviews"] or 0})', '확인 필요' if car else '-', link]))
    rows.sort(key=lambda x: x[0])
    L = [f'{fetched_range(data)} · {m["check_in"]} ~ {m["check_out"]} · 성인 {adults}명 · 출처 MyRealTrip 만 조회(야놀자 · 여기어때는 조회 안 함)',
         f'가격은 **방 하나 1박, 세금 포함**. 1인당 = 방 가격 ÷ {adults}. 거리는 직선거리(걸어서 가는 길이 아님). 조회 시점 가격이며 보증이 아니다.', '',
         '| ' + ' | '.join(head) + ' |', '|' + ':--|' * len(head)]
    L += ['| ' + ' | '.join(r[1]) + ' |' for r in rows]
    if not rows:
        L.append('| (통과한 숙소 없음) |' + ' |' * (len(head) - 1))
    L += ['']
    if pn:
        L.append('방문지(좌표 출처 k-skill-proxy): ' + ', '.join(cell(f'{k} -> {points[k]["place_name"]}') for k in pn))
    if walk_from:
        L.append(f'"도보권 추정" = {walk_from} 에서 직선 {walk_km:g} km 이내. 술자리 뒤 걸어 돌아올 수 있는지는 실제 길로 다시 본다.')
    if data.get('cap_note'):
        L.append(f'주의: {data["cap_note"]}')
    for title, items in (('확인 필요 객실만 있는 숙소(소파 · 요이불 · 침대 정보 없음)', check_only),
                         ('도보 전용 요금만 통과한 숙소(차 있으면 주차 불가)', walk_only),
                         ('수용 미달 숙소', no_cap),
                         ('매진', [x['name'] for x in data['soldout']]),
                         ('지역 밖이라 버린 숙소', [f'{x["name"]} ({x["address"]})' for x in data['dropped_region']]),
                         ('조회 실패(다음 실행에서 다시 부른다)', [f'{x["name"]}: {x["error"]}' for x in data['errors']])):
        if items:
            L += ['', f'**{title}** ({len(items)})'] + [f'- {cell(i)}' for i in items]
    L += ['', '**확인할 것**',
          '- 주차 요금 · 대수 · 조건은 MCP 응답에 없다 -> 상위 후보만 웹에서 찾고, 못 찾으면 "확인 못 함", 출처가 어긋나면 둘 다 적는다.',
          '- 저녁 방문지 중 백화점 · 도서관처럼 문 닫는 시각이 있는 곳은 영업시간을 확인한다(확인 못 했으면 "확인 못 함").',
          '- 예약 링크에는 인원이 실려 있지 않다. 예약 화면에서 성인 수를 맞춘 뒤 가격이 표와 같은지 본다.']
    if car:
        L.append('- 객실 이름에 도보 전용이 든 요금은 뺐다. 예약할 때 차량 옵션이 맞는지 확인한다.')
    return '\n'.join(L)


def cmd_table(a):
    data = need(load(a.inp), ('meta', 'stays', 'dropped_region', 'soldout', 'errors'), a.inp, 'table')
    adults = a.adults or data['meta']['adults']
    if adults != data['meta']['adults']:
        print(f'경고: 조회는 성인 {data["meta"]["adults"]}명 기준 가격이다. 1인당 계산만 {adults}명으로 바뀐다.', file=sys.stderr)
    print(build_table(data, adults, a.car, load(a.points) if a.points else None, a.walk_from, a.walk_km))


# ---------- 시험 (네트워크 없음) ----------

def check(cond, msg=''):
    """assert 대신 — python -O 로 지워지지 않는다."""
    if not cond:
        raise AssertionError(msg)


class _Resp:
    def __init__(self, body, ctype='application/json', sid=None):
        self._b, self.headers = body.encode(), {'Content-Type': ctype}
        if sid:
            self.headers['Mcp-Session-Id'] = sid

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *x):
        return False


def _widget_item(gid, name, price):
    return {'type': 'ListViewItem', 'children': [{'type': 'Box', 'children': [
        {'type': 'Text', 'value': name}, {'type': 'Badge', 'label': '무료취소'},
        {'type': 'Text', 'value': '⭐ 4.3 (1,137)'}, {'type': 'Text', 'value': price},
        {'type': 'Button', 'onClickAction': {'payload': {'target': {
            'url': f'https://accommodation.myrealtrip.com/union/products/{gid}?checkIn=2026-06-10&checkOut=2026-06-12'}}}}]}]}


def _http_err(code, headers=None):
    return urllib.error.HTTPError(MCP_URL, code, 'x', headers or {}, None)


def _fake_server(handlers, log, state=None):
    """MCP 흉내: handlers[tool](args) -> 응답 dict. 세션 id 를 주지 않는 상태 없는 서버."""
    def op(req, timeout=0):
        body = json.loads(req.data.decode())
        m = body.get('method')
        log.append((m, (body.get('params') or {}).get('name'), req.get_header('Mcp-session-id')))
        if m == 'tools/call':
            res = handlers[body['params']['name']](body['params']['arguments'])
            return _Resp(json.dumps({'jsonrpc': '2.0', 'id': body['id'], 'result': res}))
        return _Resp(json.dumps({'jsonrpc': '2.0', 'id': body.get('id'), 'result': {}}))
    return op


def _content(doc):
    return {'content': [{'type': 'text', 'text': json.dumps(doc)}]}


def _detail_doc(name, addr, rooms, sold=False, no_rooms=False):
    return {'property': {'name': name, 'grade': '4', 'reviewScore': '4.3', 'reviewCount': 10},
            'location': {'address': addr, 'latitude': 37.51, 'longitude': 127.06},
            'pricing': {'isSoldOut': sold}, 'noRoomsAvailable': no_rooms, 'rooms': rooms}


def _room(name, beds, desc, status='ON_SALE', total=None):
    return {'roomName': name, 'attributes': [{'title': beds}, {'title': '성인 3명'}], 'isFreeCancellation': True,
            'ratePlan': {'priceDescription': desc, 'totalPrice': total, 'status': status}}


def self_test():
    import argparse as ap_
    import tempfile
    # --- 침대 판별 (성인 3)
    C = lambda n, b, ad=3: classify_room(n, b, ad)[0]
    for beds in ('싱글베드 1개 + 더블베드 1개', '더블 침대 1개 및 싱글 침대 1개', '더블침대 1개 및 싱글침대 1개',
                 '싱글침대 1개,퀸침대 1개', '킹 침대 1개 및 퀸 침대 1개', '퀸베드 2개', '더블 침대 2개', '슈퍼 킹베드 1개 + 싱글베드 1개',
                 '퀸 침대 1개 + 싱글 침대 2개', '킹사이즈침대 1개 및 슈퍼싱글침대 1개'):
        check(C('디럭스 트윈', beds) == 'pass', beds)
    for beds in ('더블 침대 1개', '킹 침대 1개', '싱글 침대 2개', '퀸 침대 1개'):
        check(C('스탠다드 더블', beds) == 'no', beds)                # 속성 '성인 3명' 이 붙어도 불가
    for beds in ('퀸 침대 1개 및 요이불 2개', '퀸 침대 1개 및 소파 1개', '더블 침대 1개 + 이부자리 2개',
                 '더블 침대 1개 또는 싱글 침대 1개', ''):
        check(C('디럭스 트윈', beds) == 'check', beds)              # 소파 · 요이불 · 정보 없음 · 또는 -> 확인
    check(C('트리플 - 금연객실', '') == 'pass' and C('스위트 패밀리', '') == 'pass')
    check(C('STANDARD FAMILY TWIN', '싱글 베드 2개') == 'check' and C('한실 패밀리 온돌', '더블베드 1개') == 'check')
    check(C('Triple Room', '') == 'pass' and C('Family Suite', '') == 'pass' and C('스탠다드 3인실', '') == 'pass')
    check(C('디럭스 트윈 - 오션뷰(오션뷰, 퀸 베드2, 스마트 TV, 2인 소파, 침구 추가 불가)', '') == 'pass')  # 이름에서 읽기
    check(C('디럭스 트윈(더블+싱글)', '') == 'pass')
    check(C('도미토리 - 2층침대 4인실', '벙크베드 4개') == 'check')
    check(C('스탠다드', '더블 침대 1개', 2) == 'pass' and C('스탠다드', '싱글 침대 1개', 2) == 'no')   # 인원 일반화
    check(C('디럭스 트윈', '더블 침대 1개 및 싱글 침대 1개', 4) == 'no' and C('스위트', '더블 침대 2개', 4) == 'pass')
    check(C('10인실 단체', '', 10) == 'pass' and C('10인실 단체', '', 11) == 'no')   # N인실 두 자리
    # 경계: 바이킹 · 층 수 · 침대 추가 불가
    check(bed_capacity('프리미엄 바이킹룸', False) == 0 and C('프리미엄 바이킹룸', '') == 'check')
    check(bed_capacity('더블 12층', True) == 0 and bed_capacity('더블 12층', False) == 0)
    check(bed_capacity('더블 침대 2개', True) == 4 and bed_capacity('킹 침대 1개', True) == 2)
    rr = room_rows({'rooms': [{'roomName': 'x', 'attributes': [{'title': '침대 추가 불가'}, {'title': '엑스트라 침대 가능'},
                                                              {'title': '더블 침대 1개 및 싱글 침대 1개'}, {'title': '성인 3명'}],
                              'ratePlan': {'priceDescription': '세금포함 217,328원/박', 'totalPrice': 1, 'status': 'ON_SALE'}}]})
    check(rr[0]['beds'] == '더블 침대 1개 및 싱글 침대 1개' and rr[0]['price'] == 217328, rr)
    check(rr[0]['checkin'] == '', rr)                                  # checkInTime 없으면 빈칸
    rr = room_rows({'rooms': [{'roomName': 'y', 'attributes': [],
                              'ratePlan': {'priceDescription': '세금포함 100,000원/박', 'checkInTime': '15:00:00', 'status': 'ON_SALE'}}]})
    check(rr[0]['checkin'] == '15:00', rr)
    # --- 도보 전용
    check(is_walkin('트윈 도보전용 (더블/싱글)') and is_walkin('스탠다드 - 도보 전용') and not is_walkin('디럭스 트윈'))
    # --- 지역 거름 (한글 · 영문 · 악센트 · 우편번호 · 광주 혼동)
    check(region_ok('대한민국 서울특별시 강남구 영동대로 506, 06173', '서울'))
    check(region_ok('(06173) 서울특별시 강남구', '서울') and region_ok('한국 (06173) 서울 강남구', '서울'))
    check(region_ok('46, Teheran-ro 87-gil, Gangnam-gu, Seoul, Seoul, 한국, 135-525', '서울'))
    check(region_ok('Calle 1, SEÚL, 한국', '서울'))
    check(not region_ok('인천광역시 중구 공항로 1', '서울') and not region_ok('Jung-gu, Incheon, 한국', '서울'))
    check(not region_ok('충청남도 보령시 대천로', '서울') and region_ok('경기도 가평군 청평면', '경기'))
    check(not region_ok('1, Gwangju-si, Gyeonggi-do, 한국', '광주') and region_ok('1, Buk-gu, Gwangju, 한국', '광주'))
    check(region_ok('광주광역시 북구', '광주') and not region_ok('경기도 광주시 경안동', '광주'))
    check(region_ok('Cheongju-si, Chungcheongbuk-do, 한국', '충청북도') and region_ok('충청북도 청주시', '충북'))
    check(region_ok('Jeonju, Jeollabuk-do, 한국', '전라북도') and not region_ok('Jeonju, Jeollabuk-do', '전라남도'))
    check(region_ok('', '서울') and region_ok('아무 주소', ''))
    # --- 거리: 해운대역 -> 서면역 은 직선 약 9.5 km
    check(haversine_km(37.5, 127.0, 37.5, 127.0) == 0)
    check(abs(haversine_km(35.1631, 129.1639, 35.1578, 129.0599) - 9.5) < 0.5)
    check(abs(haversine_km(37.0, 127.0, 38.0, 127.0) - 111.2) < 0.5)
    # --- 위젯 파싱 · 가격
    doc = {'widget': {'type': 'ListView', 'children': [_widget_item('2680787', '신라스테이 삼성', '197,508원/박'),
                                                         _widget_item('1141267', '이비스 스타일', ''),
                                                         {'type': 'Text', 'value': '머리글'}]}}
    got = parse_widget(doc)
    check([g['gid'] for g in got] == ['2680787', '1141267'] and got[0]['name'] == '신라스테이 삼성', got)
    check(got[0]['list_price'] == '197,508원/박' and got[1]['list_price'] is None and got[0]['rating'].startswith('⭐'))
    check(won('세금포함 217,328원/박') == 217328 and won('') is None and won(',,, 원') is None and won(None) is None)
    check(per_person(217328, 3) == 72443 and per_person(100000, 2) == 50000)
    bad = room_rows({'rooms': [_room('a', '더블 침대 1개', ',,, 원', total='123'), _room('b', '더블 침대 1개', '가격 미정', total=99)]})
    check(bad == [], bad)                                              # totalPrice 로 채우지 않는다
    # --- SSE: 여러 data 줄 이음, 요청 id 에 맞는 메시지 고르기
    sse = 'event: message\ndata: {"id": 11,\ndata: "result": {"x": 1}}\n\nevent: message\ndata: {"method": "notifications/x"}\n\n'
    check(parse_body(sse, 'text/event-stream', 11)['result'] == {'x': 1})
    check(parse_body('{"id": 2, "result": 5}', 'application/json', 2)['result'] == 5 and parse_body('', '', 1) is None)
    # --- HTTP 재시도 (가짜 opener, 가짜 sleep)
    sleeps, calls = [], []

    def flaky(req, timeout=0):
        calls.append(1)
        if len(calls) <= 2:
            raise _http_err(429, {'Retry-After': '3'})
        return _Resp(json.dumps({'result': {'ok': 1}}), sid='S1')
    r = http(urllib.request.Request(MCP_URL), flaky, sleeps.append)
    check(json.loads(r.read())['result']['ok'] == 1 and sleeps == [3, 3] and len(calls) == 3, (sleeps, calls))
    for hdr, want in (({'Retry-After': '999'}, 120), ({'Retry-After': '-5'}, 0), ({'Retry-After': 'abc'}, 20), ({}, 20)):
        sleeps, calls = [], []

        def once(req, timeout=0, hdr=hdr):
            calls.append(1)
            if len(calls) == 1:
                raise _http_err(429, hdr)
            return _Resp('{}')
        http(urllib.request.Request(MCP_URL), once, sleeps.append)
        check(sleeps == [want], (hdr, sleeps))
    sleeps, calls = [], []

    def always(req, timeout=0):
        calls.append(1)
        raise _http_err(429)
    try:
        http(urllib.request.Request(MCP_URL), always, sleeps.append)
        raise AssertionError('429 가 계속인데 멈추지 않음')
    except urllib.error.HTTPError as e:
        check(e.code == 429 and len(calls) == ATTEMPTS and sleeps == [20, 20, 20], (calls, sleeps))
    sleeps, calls = [], []

    def five(req, timeout=0):
        calls.append(1)
        if len(calls) <= 2:
            raise _http_err(503)
        return _Resp('{}')
    http(urllib.request.Request(MCP_URL), five, sleeps.append)
    check(len(calls) == 3 and sleeps == [2, 4], (calls, sleeps))
    sleeps, calls = [], []

    def neterr(req, timeout=0):
        calls.append(1)
        raise urllib.error.URLError('down')
    try:
        http(urllib.request.Request(MCP_URL), neterr, sleeps.append)
        raise AssertionError('연결 오류가 계속인데 멈추지 않음')
    except urllib.error.URLError:
        check(len(calls) == 3, calls)

    def notfound(req, timeout=0):
        calls.append(1)
        raise _http_err(404)
    calls.clear()
    try:
        http(urllib.request.Request(MCP_URL), notfound, sleeps.append)
        raise AssertionError('404 는 재시도하지 않고 올려야 함')
    except urllib.error.HTTPError as e:
        check(e.code == 404 and len(calls) == 1)
    # --- MCP 세션
    log = []
    stateless = Mcp(_fake_server({'t': lambda a: _content({'a': 1})}, log), lambda s: None)
    stateless.tool('t', {})
    stateless.tool('t', {})
    check([x[0] for x in log].count('initialize') == 1 and [x[0] for x in log].count('tools/call') == 2, log)
    sids = []

    def with_sid(req, timeout=0):
        body = json.loads(req.data.decode())
        sids.append((body.get('method'), req.get_header('Mcp-session-id')))
        if body.get('method') == 'tools/call':
            return _Resp(json.dumps({'id': body['id'], 'result': _content({'a': 1})}))
        return _Resp(json.dumps({'id': body.get('id'), 'result': {}}), sid='SID1')
    Mcp(with_sid, lambda s: None).tool('t', {})
    check(('tools/call', 'SID1') in sids and ('initialize', None) in sids, sids)
    stale, seen = {'n': 0}, []

    def stale_op(req, timeout=0):
        body = json.loads(req.data.decode())
        seen.append(body.get('method'))
        if body.get('method') == 'tools/call':
            stale['n'] += 1
            if stale['n'] == 1:
                raise _http_err(404)
            return _Resp(json.dumps({'id': body['id'], 'result': _content({'ok': 1})}))
        return _Resp(json.dumps({'id': body.get('id'), 'result': {}}), sid='N%d' % seen.count('initialize'))
    check(Mcp(stale_op, lambda s: None).tool('t', {}) == {'ok': 1} and seen.count('initialize') == 2, seen)
    # --- 도구 응답 검증: isError · dict 아님 · SSE 끝 알림
    for bad_res in ({'isError': True, 'content': [{'type': 'text', 'text': 'boom'}]},
                    {'content': [{'type': 'text', 'text': '[1, 2]'}]}, {'content': []}):
        try:
            Mcp(_fake_server({'t': lambda a, b=bad_res: b}, []), lambda s: None).tool('t', {})
            raise AssertionError('나쁜 응답을 받아들임')
        except RuntimeError:
            pass

    def sse_op(req, timeout=0):
        body = json.loads(req.data.decode())
        if body.get('method') == 'tools/call':
            msg = json.dumps({'jsonrpc': '2.0', 'id': body['id'], 'result': _content(doc)})
            return _Resp('data: ' + msg + '\n\ndata: {"method": "notifications/progress"}\n\n', 'text/event-stream')
        return _Resp('{}')
    check(len(parse_widget(Mcp(sse_op, lambda s: None).tool('searchStays', {}))) == 2)
    # --- 표
    stay = lambda gid, name, rooms: dict(gid=gid, name=name, grade='4', score='4.3', reviews=10, address='서울', lat=35.16,
                                         lon=129.16, fetched_at='2026-11-30 10:00', rooms=rooms)
    rm = lambda n, b, p, fc=True, ci='': dict(name=n, beds=b, price=p, status='ON_SALE', free_cancel=fc, checkin=ci)
    data = dict(meta=dict(check_in='2026-06-10', check_out='2026-06-12', adults=3), cap_note='상세 8곳 중 3곳만 채움: 호출 상한',
                dropped_region=[dict(name='보령호텔', address='충남', fetched_at='2026-11-30 11:00')],
                soldout=[dict(name='만실호텔', fetched_at='2026-11-30 10:30')], errors=[], stays=[
                    stay('1', 'A호텔', [rm('디럭스 트윈', '더블 침대 1개 및 싱글 침대 1개', 240000, ci='15:00'), rm('스탠다드 더블', '더블 침대 1개', 100000)]),
                    stay('2', 'B호텔', [rm('트윈 도보전용', '더블 침대 1개 및 싱글 침대 1개', 90000)]),
                    stay('3', 'C|호텔\n별관', [rm('디럭스', '퀸 침대 1개 및 소파 1개', 120000)]),
                    stay('4', 'D호텔', [rm('스탠다드 더블', '더블 침대 1개', 80000)]),
                    stay('5', 'E호텔', [rm('트리플', '', 150000)])])
    pts = {'해운대해수욕장': dict(place_name='해운대해수욕장', lat=35.1587, lon=129.1604)}
    t = build_table(data, 3, True, pts, '해운대', 1.5)
    check('| A호텔 (도보권 추정) |' in t and '240,000원' in t and '1인당' in t and '방 하나 1박, 세금 포함' in t, t)
    check('B호텔' in t.split('도보 전용 요금만')[1] and 'C\\|호텔 별관 - 디럭스' in t and 'D호텔' in t.split('수용 미달')[1], t)
    check('보령호텔' in t and '만실호텔' in t and '확인 필요' in t and '직선' in t)
    check(t.splitlines()[0].startswith('가격 조회 2026-11-30 10:00 ~ 2026-11-30 11:00'), t.splitlines()[0])
    check('상세 8곳 중 3곳만 채움: 호출 상한' in t and '영업시간' in t and '성인 수를 맞춘' in t)
    row_a = next(ln for ln in t.splitlines() if ln.startswith('| A호텔'))
    check('240,000원' in row_a and '확인 필요' in row_a and 'checkIn=2026-06-10&checkOut=2026-06-12' in row_a)
    row_e = next(ln for ln in t.splitlines() if ln.startswith('| E호텔'))
    cells = lambda ln: [c.strip() for c in ln.strip().strip('|').split(' | ')]
    hdr = next((ln for ln in t.splitlines() if ln.startswith('| 숙소')), None)
    check(hdr is not None and cells(hdr)[5] == '입실', hdr)
    check(cells(row_a)[5] == '15:00' and cells(row_e)[5] == '', (row_a, row_e))
    t2 = build_table(data, 3, False, None, None, 1.5)
    check('90,000원' in t2 and '도보 전용 요금만' not in t2)
    # --- 파일 단계 (임시 폴더, 가짜 서버)
    with tempfile.TemporaryDirectory() as td:
        sp, rp, pp = (os.path.join(td, n) for n in ('stays.json', 'rooms.json', 'points.json'))
        save(sp, {'k': '한글'})
        check(load(sp) == {'k': '한글'} and not os.path.exists(sp + '.tmp') and load(os.path.join(td, 'none')) is None)
        os.remove(sp)
        items = {'k1': [('1', 'A', '100,000원/박'), ('2', 'B', '90,000원/박'), ('3', 'C', '110,000원/박'),
                        ('4', 'D', '120,000원/박'), ('5', 'E', '130,000원/박')],
                 'k2': [('3', 'C', '110,000원/박'), ('6', 'F', '140,000원/박'), ('7', 'G', '150,000원/박')]}
        good = [_room('디럭스 트윈', '더블 침대 1개 및 싱글 침대 1개', '세금포함 240,000원/박')]
        dets = {1: _detail_doc('A', '서울특별시 강남구', good),
                2: _detail_doc('B', 'Jung-gu, Incheon, 한국', good),
                3: _detail_doc('C', '서울 강남구', [_room('x', '더블 침대 1개', ',,, 원', total='123')]),
                4: _detail_doc('D', '서울 강남구', []),
                5: _detail_doc('E', '서울 강남구', good, sold=True),
                6: _detail_doc('F', '서울 강남구', good),
                7: _detail_doc('G', '서울 강남구', 'oops')}
        slog, asked = [], []
        H = {'searchStays': lambda a: _content({'widget': {'children': [_widget_item(*x) for x in items[a['keyword']]]}}),
             'getStayDetail': lambda a: (asked.append(a['gid']), _content(dets[a['gid']]))[1]}
        mk = lambda: Mcp(_fake_server(H, slog), lambda s: None)
        ns = ap_.Namespace(keywords='k1,k2', check_in='2026-06-10', check_out='2026-06-12', adults=3, children=0, parking=True,
                           max_price=None, types=None, region='서울', size=20, out=sp)
        cmd_search(ns, mk())
        sd = load(sp)
        check(len(sd['stays']) == 7 and [s for s in sd['stays'] if s['gid'] == '3'][0]['keywords'] == ['k1', 'k2'], sd)
        check(sd['keywords_done'] == ['k1', 'k2'] and set(sd['fetched']) == {'k1', 'k2'})
        n_search = len([x for x in slog if x[1] == 'searchStays'])
        cmd_search(ns, mk())
        check(len([x for x in slog if x[1] == 'searchStays']) == n_search, '끝난 키워드를 다시 불렀다')
        try:
            cmd_search(ap_.Namespace(**dict(vars(ns), adults=2)), mk())
            raise AssertionError('조건이 다른데 이어 받음')
        except SystemExit:
            pass
        empty_ns = ap_.Namespace(**dict(vars(ns), keywords='k3', out=os.path.join(td, 'e.json')))
        H['searchStays'] = lambda a: _content({'note': 'no widget'})
        cmd_search(empty_ns, mk())
        check(load(empty_ns.out) is None, 'widget 없는 응답을 끝난 것으로 쳐서 저장함')
        H['searchStays'] = lambda a: _content({'widget': {'children': []}})
        cmd_search(empty_ns, mk())
        check(load(empty_ns.out)['keywords_done'] == ['k3'])        # widget 이 있고 0 건이면 끝난 것
        dn = ap_.Namespace(inp=sp, top=10, out=rp)
        cmd_detail(dn, mk())
        rd = load(rp)
        check({s['gid'] for s in rd['stays']} == {'1', '6'} and [x['gid'] for x in rd['dropped_region']] == ['2'], rd)
        check([x['gid'] for x in rd['soldout']] == ['5'] and {x['gid'] for x in rd['errors']} == {'3', '4', '7'}, rd['errors'])
        check(all(s.get('fetched_at') for s in rd['stays']) and rd['cap_note'] is None)
        dets[3] = _detail_doc('C', '서울 강남구', good)
        asked.clear()
        cmd_detail(dn, mk())
        rd = load(rp)
        check(sorted(asked) == [3, 4, 7], asked)     # 3 · 4 · 7 만 다시, 1 · 2 · 5 · 6 은 건너뜀
        check('3' in {s['gid'] for s in rd['stays']} and {x['gid'] for x in rd['errors']} == {'4', '7'}, rd['errors'])
        # 호출 상한: 모두 지역 밖인 숙소 7 곳, --top 2 -> 6 번 부르고 0 곳
        far = os.path.join(td, 'far.json')
        save(far, {'meta': sd['meta'], 'keywords_done': ['k'], 'stays': [
            dict(gid=str(10 + i), name=f'F{i}', list_price=f'{100 + i},000원/박', keywords=['k']) for i in range(7)]})
        for i in range(7):
            dets[10 + i] = _detail_doc(f'F{i}', 'Jung-gu, Incheon', good)
        cmd_detail(ap_.Namespace(inp=far, top=2, out=os.path.join(td, 'far_rooms.json')), mk())
        fr = load(os.path.join(td, 'far_rooms.json'))
        check(fr['cap_note'] == '상세 2곳 중 0곳만 채움: 호출 상한' and len(fr['dropped_region']) == 6, fr)
        # 단계 순서 · 같은 파일 거부
        for fn, args in ((cmd_table, ap_.Namespace(inp=sp, adults=None, car=False, points=None, walk_from=None, walk_km=1.5)),
                         (lambda a: cmd_detail(a, mk()), ap_.Namespace(inp=rp, top=1, out=os.path.join(td, 'x.json')))):
            try:
                fn(args)
                raise AssertionError('다른 단계의 파일을 받아들임')
            except SystemExit as e:
                check('읽는 파일이 아니다' in str(e), e)
        for bad_ns in (ap_.Namespace(cmd='detail', inp=sp, out=sp), ap_.Namespace(cmd='search', out=os.path.join(td, 'no', 'x.json')),
                       ap_.Namespace(cmd='search', out=sp, adults=0, children=0, check_in='2026-06-10', check_out='2026-06-12'),
                       ap_.Namespace(cmd='search', out=sp, adults=2, children=0, check_in='2026-06-12', check_out='2026-06-10'),
                       ap_.Namespace(cmd='search', out=sp, adults=2, children=0, check_in='06/10', check_out='2026-06-12')):
            try:
                check_args(bad_ns)
                raise AssertionError('나쁜 인자를 받아들임')
            except SystemExit:
                pass
        # geocode: 정상 · 좌표 없는 문서 · 오류 -> 계속하고 실패를 알린다
        def proxy(req, timeout=0):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(req.full_url).query)['q'][0]
            if q == 'bad':
                raise _http_err(404)
            doc_ = {'place_name': 'P', 'y': '37.5', 'x': '127.0'} if q == 'ok' else (
                {'y': '37.5', 'x': '127.0'} if q == 'noname' else {'place_name': 'Q'})
            return _Resp(json.dumps({'documents': [doc_]}))
        fails = cmd_geocode(ap_.Namespace(places='ok,bad,nocoord,noname', out=pp), proxy, lambda s: None)
        gp = load(pp)
        check(fails == ['bad', 'nocoord'] and gp['ok']['lat'] == 37.5 and gp['noname']['place_name'] == 'noname', (fails, gp))
        # 표 전체 흐름(저장한 파일에서)
        tt = build_table(load(rp), 3, True, gp, 'ok', 1.5)
        check('조회' in tt.splitlines()[0] and '| A |' in tt, tt)
    print('self-test ok')


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--self-test', action='store_true')
    sub = ap.add_subparsers(dest='cmd')
    s = sub.add_parser('search', help='키워드마다 searchStays')
    s.add_argument('--keywords', required=True, help='쉼표로 구분(예: 해운대역,서면역)')
    s.add_argument('--check-in', required=True)
    s.add_argument('--check-out', required=True)
    s.add_argument('--adults', type=int, required=True)
    s.add_argument('--children', type=int, default=0)
    s.add_argument('--parking', action='store_true', help='services=[PARKING] 로 검색')
    s.add_argument('--max-price', type=int)
    s.add_argument('--types', help='예: HOTELS,MOTELS,HOSTELS,BNB_V2')
    s.add_argument('--region', help='주소가 이 지역으로 시작하는 숙소만 남긴다(detail 단계). 예: 서울')
    s.add_argument('--size', type=int, default=20)
    s.add_argument('--out', required=True)
    d = sub.add_parser('detail', help='숙소마다 getStayDetail')
    d.add_argument('--in', dest='inp', required=True)
    d.add_argument('--top', type=int, default=15, help='남길 숙소 수(목록 가격 낮은 순으로 부르고, 호출은 3배까지)')
    d.add_argument('--out', required=True)
    g = sub.add_parser('geocode', help='방문지 이름 -> 좌표')
    g.add_argument('--places', required=True)
    g.add_argument('--out', required=True)
    t = sub.add_parser('table', help='마크다운 표')
    t.add_argument('--in', dest='inp', required=True)
    t.add_argument('--adults', type=int)
    t.add_argument('--car', action='store_true', help='도보 전용 요금을 빼고 주차 칸을 둔다')
    t.add_argument('--points')
    t.add_argument('--walk-from', help='술자리 마지막 방문지 이름(points 의 키 앞머리). 걸어 돌아올 만한 숙소에 표시')
    t.add_argument('--walk-km', type=float, default=1.5)
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not a.cmd:
        ap.error('search | detail | geocode | table | --self-test')
    check_args(a)
    if a.cmd == 'search':
        cmd_search(a, Mcp())
    elif a.cmd == 'detail':
        cmd_detail(a, Mcp())
    elif a.cmd == 'geocode':
        if cmd_geocode(a):
            sys.exit(1)
    elif a.cmd == 'table':
        cmd_table(a)


if __name__ == '__main__':
    main()
