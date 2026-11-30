#!/usr/bin/env python3
"""국토교통부 전월세 실거래(k-skill-proxy 경유)로 동 · 유형별 월세 기준값을 낸다. 표준 라이브러리만 쓴다.

예:
  python3 actual_rent.py --region "서울 관악구" --months 202608,202609,202610 \
      --deposit 1000-3000 --area 16-35 --out rent.json
  python3 actual_rent.py --self-test

나가는 것: 지역 이름, 법정동 코드, 연월만 (https://k-skill-proxy.nomadamas.org). 키 불필요.
집계: 월세 > 0, 보증금 · 전용면적 범위 안, 기본은 신규 계약만(갱신은 낮게 나와 호가 비교를 흐린다).
"""
import argparse
import json
import os
import statistics
import sys
import time
import urllib.parse
import urllib.request

BASE = os.environ.get('KSKILL_PROXY_BASE_URL', 'https://k-skill-proxy.nomadamas.org') + '/v1/real-estate'
TYPES = ('officetel', 'villa', 'single-house')
LABEL = {'officetel': '오피스텔', 'villa': '연립다세대', 'single-house': '단독다가구'}
CAP = 1000  # 프록시의 한 번 최대 건수. 이만큼 오면 그 달은 잘렸을 수 있다


def get(path, **q):
    req = urllib.request.Request(f'{BASE}/{path}?' + urllib.parse.urlencode(q), headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def rng(s):
    lo, hi = s.split('-')
    return float(lo), float(hi)


def summarize(items, deposit, area, new_only=True):
    """items -> {(유형, 동): {n, median, q1, low, high}}. 동은 district 의 첫 낱말(읍면이면 둘째까지)."""
    groups = {}
    for kind, rows in items.items():
        for it in rows:
            rent, dep, a = it.get('monthly_rent_10k') or 0, it.get('deposit_10k'), it.get('area_m2')
            if rent <= 0 or dep is None or a is None:
                continue
            if not (deposit[0] <= dep <= deposit[1] and area[0] <= a <= area[1]):
                continue
            if new_only and it.get('contract_type') not in (None, '', '신규'):
                continue
            words = (it.get('district') or '?').split()
            dong = ' '.join(words[:2]) if words and words[0][-1] in '읍면' else words[0]
            groups.setdefault((LABEL[kind], dong), []).append(rent)
    out = {}
    for k, v in groups.items():
        v.sort()
        out[k] = dict(n=len(v), median=statistics.median(v), q1=(statistics.quantiles(v, n=4)[0] if len(v) >= 4 else None),
                      low=v[0], high=v[-1])
    return out


def self_test():
    items = {'officetel': [dict(monthly_rent_10k=50, deposit_10k=1000, area_m2=20, district='봉천동', contract_type='신규'),
                           dict(monthly_rent_10k=60, deposit_10k=1000, area_m2=22, district='봉천동', contract_type='신규'),
                           dict(monthly_rent_10k=30, deposit_10k=1000, area_m2=22, district='봉천동', contract_type='갱신'),
                           dict(monthly_rent_10k=0, deposit_10k=20000, area_m2=22, district='봉천동')],
             'villa': [dict(monthly_rent_10k=40, deposit_10k=2000, area_m2=30, district='남양읍 남양리', contract_type='신규')]}
    s = summarize(items, (1000, 3000), (16, 35))
    assert s[('오피스텔', '봉천동')]['n'] == 2 and s[('오피스텔', '봉천동')]['median'] == 55, s
    assert s[('연립다세대', '남양읍 남양리')]['median'] == 40, s
    assert ('오피스텔', '봉천동') in summarize(items, (1000, 3000), (16, 35), new_only=False)
    print('self-test ok')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--region', help='예: "서울 관악구", "화성시" (여러 코드가 나오면 모두 받는다)')
    ap.add_argument('--months', help='YYYYMM 쉼표 구분, 예: 202608,202609,202610')
    ap.add_argument('--deposit', default='1000-3000', help='보증금 범위(만 원)')
    ap.add_argument('--area', default='16-35', help='전용면적 범위(㎡)')
    ap.add_argument('--types', default=','.join(TYPES))
    ap.add_argument('--all-contracts', action='store_true', help='갱신 계약도 넣는다')
    ap.add_argument('--out')
    ap.add_argument('--self-test', action='store_true')
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not (a.region and a.months):
        ap.error('--region 과 --months 가 필요하다')
    codes = get('region-code', q=a.region).get('results', [])
    if not codes:
        sys.exit(f'지역 코드를 못 찾음: {a.region}')
    report = []
    for c in codes:
        items, truncated, errors = {}, [], []
        for kind in a.types.split(','):
            items[kind] = []
            for ym in a.months.split(','):
                try:
                    got = get(f'{kind}/rent', lawd_cd=c['lawd_cd'], deal_ymd=ym, num_of_rows=CAP).get('items', [])
                except Exception as e:  # 실패는 숨기지 않고 보고에 남긴다
                    errors.append(f'{kind} {ym}: {e}')
                    continue
                if len(got) >= CAP:
                    truncated.append(f'{LABEL[kind]} {ym}')
                items[kind] += got
                time.sleep(0.3)
        s = summarize(items, rng(a.deposit), rng(a.area), new_only=not a.all_contracts)
        report.append(dict(lawd_cd=c['lawd_cd'], name=c['name'], truncated=truncated, errors=errors,
                           groups=[dict(type=k[0], dong=k[1], **v) for k, v in sorted(s.items(), key=lambda x: (x[0][0], -x[1]['n']))]))
    text = json.dumps(dict(source='국토교통부 전월세 실거래 (k-skill-proxy)', months=a.months, deposit=a.deposit, area=a.area,
                           new_only=not a.all_contracts, regions=report), ensure_ascii=False, indent=1)
    if a.out:
        open(a.out, 'w', encoding='utf-8').write(text)
    print(text if not a.out else f'saved {a.out}')


if __name__ == '__main__':
    main()
