#!/usr/bin/env python3
"""역(또는 집) 좌표 -> 회사 좌표의 대중교통 최단 시간 · 요금 · 경로를 ODsay 로 잰다. 표준 라이브러리 + curl.

예:
  python3 commute_odsay.py --dest 126.9780,37.5665 --points points.json --out commute.json
  python3 commute_odsay.py ... --interface en0     # VPN · Tailscale 출구 노드를 비켜 등록 IP 로 보낼 때
  python3 commute_odsay.py --self-test

points.json: {"사당역": [126.9816, 37.4766], ...}  (경도, 위도 순서)
키: 환경 변수 ODSAY_API_KEY, 없으면 --key-file 의 `ODSAY_API_KEY=...` 줄. 키는 명령줄 인자로 넘기지 않는다.

ODsay 에서 겪은 것:
- 하루 한도를 넘으면 HTTP 200 본문의 error.code 가 "429" 다. 상태 코드가 아니라 본문을 본다. 걸리면 즉시 멈춘다.
- error.code "500" [ApiKeyAuthFailed] 는 대개 공인 IP 가 키에 등록한 IP 와 다를 때다(VPN, Tailscale 출구 노드).
- 한도 숫자와 초기화 시각은 공개 문서에 없다. 한 키에서 하루 약 33 회에 걸린 적이 있다. 점을 줄인 뒤 부른다.
- 새벽 버스가 든 경로는 출근 경로가 아니라서 뺀다. 버스만 쓰는 경로가 있으면 따로 적는다(광역버스 비교용).
결과는 점마다 바로 저장하고, 다시 돌리면 끝난 점은 건너뛴다.
"""
import argparse
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.parse

URL = 'https://api.odsay.com/v1/api/searchPubTransPathT?'
NO_ROUTE = {'3', '4', '5', '6', '-98', '-99'}  # ODsay 안내: 주변 정류장 없음 · 지역 밖 · 700 m 안 · 결과 없음


def parse(body):
    paths = []
    for p in body['result'].get('path', []):
        segs, tr, dawn, only_bus = [], -1, False, True
        for s in p['subPath']:
            k = s['trafficType']
            if k == 1:
                segs.append(s['lane'][0]['name'].replace('수도권 ', '') + ' ' + str(s['sectionTime']))
                only_bus = False
                tr += 1
            elif k == 2:
                b = s['lane'][0]
                dawn = dawn or '새벽' in b['busNo']
                segs.append('버스' + b['busNo'] + ' ' + str(s['sectionTime']))
                tr += 1
            elif k != 3:  # 3 = 도보
                segs.append('기타' + str(k) + ' ' + str(s.get('sectionTime')))
                only_bus = False
                tr += 1
        if not dawn:
            paths.append(dict(t=p['info']['totalTime'], fare=p['info']['payment'], tr=max(tr, 0), segs=segs, only_bus=only_bus))
    if not paths:
        return None
    paths.sort(key=lambda x: x['t'])
    best, bus = paths[0], next((x for x in paths if x['only_bus']), None)
    return dict(minutes=best['t'], fare=best['fare'], transfers=best['tr'], route=' > '.join(best['segs']),
                bus_minutes=bus['t'] if bus else None, bus_fare=bus['fare'] if bus else None,
                bus_route=' > '.join(bus['segs']) if bus else None)


def classify(body):
    err = body.get('error')
    if err:
        err = err[0] if isinstance(err, list) else err
        code = str(err.get('code'))
        if code == '429':
            return 'quota', code
        if code == '500' and 'ApiKeyAuthFailed' in str(err.get('message')):
            return 'ip', code
        return ('no_route' if code in NO_ROUTE else 'error'), f"{code} {err.get('message')}"
    route = parse(body)
    return ('ok', route) if route else ('no_route', None)


def call(key, xy, dest, interface):
    q = urllib.parse.urlencode({'apiKey': key, 'SX': xy[0], 'SY': xy[1], 'EX': dest[0], 'EY': dest[1], 'OPT': 0, 'SearchPathType': 0})
    cfg = f'url = "{URL}{q}"\nsilent\nmax-time = 30\n' + (f'interface = {interface}\n' if interface else '')
    r = subprocess.run(['curl', '-K', '-'], input=cfg, capture_output=True, text=True)  # 키가 argv 에 남지 않게 stdin 설정
    return json.loads(r.stdout or '{}')


def load_key(path):
    if os.environ.get('ODSAY_API_KEY'):
        return os.environ['ODSAY_API_KEY']
    for line in open(os.path.expanduser(path), encoding='utf-8'):
        if line.startswith('ODSAY_API_KEY='):
            return line.split('=', 1)[1].strip().strip('"').strip("'")
    sys.exit('ODSAY_API_KEY 를 찾지 못함')


def self_test():
    body = {'result': {'path': [
        {'info': {'totalTime': 30, 'payment': 1550}, 'subPath': [{'trafficType': 3}, {'trafficType': 1, 'sectionTime': 25, 'lane': [{'name': '수도권 2호선'}]}]},
        {'info': {'totalTime': 20, 'payment': 2500}, 'subPath': [{'trafficType': 2, 'sectionTime': 18, 'lane': [{'busNo': 'N61새벽', 'type': 1}]}]},
        {'info': {'totalTime': 40, 'payment': 3000}, 'subPath': [{'trafficType': 2, 'sectionTime': 35, 'lane': [{'busNo': 'G6010', 'type': 4}]}]}]}}
    r = parse(body)
    assert r is not None
    assert r['minutes'] == 30 and r['route'] == '2호선 25' and r['transfers'] == 0, r  # 새벽 버스 20 분은 빠진다
    assert r['bus_minutes'] == 40 and r['bus_route'] == '버스G6010 35', r
    assert classify({'error': [{'code': '429', 'message': 'Daily quota exceeded'}]})[0] == 'quota'
    assert classify({'error': {'code': '500', 'message': '[ApiKeyAuthFailed] ApiKey authentication failed.'}})[0] == 'ip'
    assert classify({'error': [{'code': '-98', 'message': ''}]})[0] == 'no_route'
    print('self-test ok')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dest', help='회사 좌표 "경도,위도"')
    ap.add_argument('--points', help='{"이름": [경도, 위도]} JSON 파일')
    ap.add_argument('--out', help='결과 JSON (있으면 이어 받는다)')
    ap.add_argument('--interface', help='curl 로 보낼 네트워크 인터페이스(예: en0)')
    ap.add_argument('--key-file', default='~/.config/k-skill/secrets.env')
    ap.add_argument('--self-test', action='store_true')
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not (a.dest and a.points and a.out):
        ap.error('--dest, --points, --out 이 필요하다')
    key, dest = load_key(a.key_file), a.dest.split(',')
    out = pathlib.Path(a.out)
    done = json.loads(out.read_text(encoding='utf-8')) if out.exists() else {}
    for name, xy in json.load(open(a.points, encoding='utf-8')).items():
        if name in done:
            continue
        kind, value = classify(call(key, xy, dest, a.interface))
        if kind == 'quota':
            sys.exit(f'하루 한도(429)에 걸려 {name} 에서 멈춤. 끝난 점 {len(done)} 개는 {out} 에 있다')
        if kind == 'ip':
            sys.exit('ApiKeyAuthFailed: 공인 IP 가 키의 등록 IP 와 다르다. VPN · Tailscale 출구 노드를 끄거나 --interface 로 등록 IP 의 인터페이스를 준다')
        if kind == 'error':
            sys.exit(f'ODsay 오류 {value} ({name})')
        done[name] = value if kind == 'ok' else None
        out.write_text(json.dumps(done, ensure_ascii=False, indent=1), encoding='utf-8')
        print(name, (value['minutes'], value['fare'], value['route']) if isinstance(value, dict) else '경로 없음')
        time.sleep(1)


if __name__ == '__main__':
    main()
