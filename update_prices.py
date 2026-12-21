"""Fetch Prime weapon, Warframe and Sentinel set prices from warframe.market and patch the price-table page.

Usage: python3 update_prices.py <page.html>
Replaces the `const DATA = [...]` array and the `const UPDATED = "YYYY-MM-DD HH:MM";` (JST) stamp in place.
"""
import json, re, sys, time, urllib.request, urllib.error
from datetime import datetime, timezone, timedelta

API = 'https://api.warframe.market'
JST = timezone(timedelta(hours=9))


def get(path, headers=None):
    h = {'User-Agent': 'prime-price-table/1.0', 'Language': 'en', 'Platform': 'pc', 'Crossplay': 'true'}
    h.update(headers or {})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(API + path, headers=h), timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < 4:
                time.sleep(2 + attempt * 2)
                continue
            raise
        except urllib.error.URLError:
            if attempt < 4:
                time.sleep(3)
                continue
            raise


def main(page):
    items = get('/v2/items')['data']
    weapons = [i for i in items if {'prime', 'weapon', 'set'} <= set(i['tags'])]
    frames = [i for i in items if {'prime', 'warframe', 'set'} <= set(i['tags'])]
    sentinels = [i for i in items if {'prime', 'sentinel', 'set'} <= set(i['tags'])]
    if len(weapons) < 80 or len(frames) < 30 or len(sentinels) < 4:
        sys.exit(f'Too few prime sets found (weapons {len(weapons)}, warframes {len(frames)}, sentinels {len(sentinels)}); aborting without changes.')
    sets = weapons + frames + sentinels
    rows, failed = [], []
    for s in sets:
        tags = s['tags']
        cat = ('w' if 'warframe' in tags else 'e' if 'sentinel' in tags else
               'm' if 'melee' in tags else 's' if 'secondary' in tags else 'p')
        row = {'n': s['i18n']['en']['name'].removesuffix(' Set').replace(' Prime', ''), 'slug': s['slug'],
               'c': cat, 'aw': 'archwing' in tags, 'du': s.get('ducats') or 0,
               's': None, 'b': None, 'v48': 0, 'a48': None, 'v7': 0, 'a7': None}
        try:
            top = get(f"/v2/orders/item/{s['slug']}/top")['data']
            sell = sorted(o['platinum'] for o in top.get('sell', []))
            buy = sorted((o['platinum'] for o in top.get('buy', [])), reverse=True)
            row['s'] = sell[0] if sell else None
            row['b'] = buy[0] if buy else None
        except Exception as e:
            failed.append((s['slug'], 'orders', str(e)))
        time.sleep(0.4)
        try:
            st = get(f"/v1/items/{s['slug']}/statistics")['payload']['statistics_closed']
            h = st.get('48hours') or []
            v = sum(x.get('volume', 0) for x in h)
            row['v48'] = v
            row['a48'] = round(sum(x['avg_price'] * x['volume'] for x in h) / v, 1) if v else None
            d = (st.get('90days') or [])[-7:]
            v7 = sum(x.get('volume', 0) for x in d)
            row['v7'] = v7
            row['a7'] = round(sum(x['avg_price'] * x['volume'] for x in d) / v7, 1) if v7 else None
        except Exception as e:
            failed.append((s['slug'], 'statistics', str(e)))
        time.sleep(0.4)
        rows.append(row)
    if len(failed) > len(sets) // 5:
        sys.exit(f'{len(failed)} requests failed; aborting without changes. First: {failed[:3]}')
    for r in rows:  # integers render without a trailing .0
        for k in ('a48', 'a7'):
            if r[k] is not None and float(r[k]).is_integer():
                r[k] = int(r[k])
    html = open(page, encoding='utf-8').read()
    data = json.dumps(rows, ensure_ascii=False, separators=(',', ':'))
    html, n1 = re.subn(r'const DATA = \[.*?\];\n', lambda m: f'const DATA = {data};\n', html, count=1, flags=re.S)
    stamp = datetime.now(JST).strftime('%Y-%m-%d %H:%M')
    html, n2 = re.subn(r'const UPDATED = "[^"]*";', f'const UPDATED = "{stamp}";', html, count=1)
    if n1 != 1 or n2 != 1:
        sys.exit(f'Page markers not found (data={n1}, stamp={n2}); aborting without changes.')
    open(page, 'w', encoding='utf-8').write(html)
    counts = {c: sum(1 for r in rows if r['c'] == c) for c in 'psmwe'}
    print(f'OK {stamp} JST: {len(rows)} sets (warframe {counts["w"]}, primary {counts["p"]}, secondary {counts["s"]}, melee {counts["m"]}, sentinel {counts["e"]}), {len(failed)} failed requests')
    for f in failed:
        print('FAILED', *f)


if __name__ == '__main__':
    main(sys.argv[1])
