#!/usr/bin/env python3
"""Validate the snapshot and generate self-contained Pages HTML and CSV."""
import csv,datetime as dt,io,json,re
from pathlib import Path
root=Path(__file__).resolve().parent
docs=root/'docs'
data=json.loads((docs/'snapshot.json').read_text())
from refresh import RANK_LIMIT
from discover import BASE, generate, seo, structured
rows=data['addresses'];count=len(rows);assert count==RANK_LIMIT and data['schema_version']==2
assert [r['rank'] for r in rows]==list(range(1,count+1))
assert len({r['address'] for r in rows})==count
assert sorted(rows,key=lambda r:(-r['balance_sats'],r['address']))==rows
assert all(type(r['balance_sats']) is int and r['balance_sats']>0 for r in rows)
assert data['total_sats']==sum(r['balance_sats'] for r in rows)
assert data['price_usd']>0 and data['candidates_checked']>=count
def flags(r):
 assert type(r['ever_spent']) is bool
 assert r['ever_spent']==(r['confirmed_outputs_spent']>0)
 assert bool(r['last_spent'])==r['ever_spent']
 assert r['confirmed_outputs_received']>0 and r['confirmed_outputs_spent']<=r['confirmed_outputs_received']
 assert r['last_received']
 for kind in ['last_received','last_spent']:
  e=r[kind]
  if e is not None:
   assert re.fullmatch('[0-9a-f]{64}',e['txid']) and 0<e['height']<=data['activity_observed_tip']
   assert dt.datetime.fromisoformat(e['utc']) <= dt.datetime.fromisoformat(r['activity_checked_utc'])+dt.timedelta(hours=2)
for r in rows:flags(r)
def record(r):
 v={k:r[k] for k in ['rank','address','balance_sats','label','address_type','balance_source','balance_checked_utc','ever_spent','confirmed_outputs_received','confirmed_outputs_spent','activity_source','activity_checked_utc']}
 v['activity_revalidated_from_utc']=r.get('activity_revalidated_from_utc')
 for kind in ['last_received','last_spent']:
  for k in ['utc','height','txid']:v[f'{kind}_{k}']=(r[kind] or {}).get(k)
 return v
items=list(map(record,rows));buf=io.StringIO(newline='')
w=csv.DictWriter(buf,fieldnames=list(items[0]),lineterminator='\n');w.writeheader();w.writerows(items)
snap=lambda x:json.dumps(x,separators=(',',':')).replace('<','\\u003c')
metadata=seo(f'Bitcoin Rich List: Top {count:,} Bitcoin Addresses',
             f'Explore the top {count:,} Bitcoin addresses by confirmed BTC balance. Search the rankings, compare last received and spent dates, and download the data.', BASE)
page=(root/'site.html').read_text().replace('%%COUNT%%',f'{count:,}').replace('%%CSV_FIELDS%%',snap(list(items[0]))).replace('%%DATA%%',snap(data)).replace('%%SEO%%',metadata).replace('%%DATASET%%',structured(data))
(docs/'bitcoin-rich-list.csv').write_bytes(buf.getvalue().encode())
(docs/'index.html').write_text(page)
generate(docs,data)
print(len(rows),sum(r['ever_spent'] for r in rows),sum(not r['ever_spent'] for r in rows))
