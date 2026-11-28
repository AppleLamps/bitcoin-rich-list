#!/usr/bin/env python3
"""Embed the validated snapshot into a dependency-free GitHub Pages page."""
import csv,json,sys,re
from pathlib import Path
root=Path(__file__).resolve().parent
data=json.loads((root/'docs'/'snapshot.json').read_text())
rows=data['addresses']; assert len(rows)==100
assert [r['rank'] for r in rows]==list(range(1,101))
assert len({r['address'] for r in rows})==100
assert sorted(rows,key=lambda r:(-r['balance_sats'],r['address']))==rows
assert all(type(r['balance_sats']) is int and r['balance_sats']>0 for r in rows)
assert data['total_sats']==sum(r['balance_sats'] for r in rows)
assert data['price_usd']>0 and data['candidates_checked']>=100
with (root/'docs'/'bitcoin-rich-list.csv').open() as f: assert [int(r['balance_sats']) for r in csv.DictReader(f)]==[r['balance_sats'] for r in rows]
page=(root/'site.html').read_text().replace('%%DATA%%',json.dumps(data,separators=(',',':')).replace('<','\\u003c'))
(root/'docs'/'index.html').write_text(page)
