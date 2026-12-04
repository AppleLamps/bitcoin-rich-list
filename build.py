#!/usr/bin/env python3
"""Validate the snapshot and generate self-contained Pages HTML and CSV."""
import csv,datetime as dt,io,json,re
from pathlib import Path
root=Path(__file__).resolve().parent
docs=root/'docs'
data=json.loads((docs/'snapshot.json').read_text())
from refresh import RANK_LIMIT
from discover import BASE, CHUNK, btc, event_cell, generate, seo, snapshot_height, structured
from html import escape as _esc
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
def rankindex(data):
 rows=data['addresses'];total=len(rows)
 chunks=[(f'ranks-{i+1}-{min(i+CHUNK,total)}.html',rows[i:i+CHUNK]) for i in range(0,total,CHUNK)]
 links=''.join(f'<li><a href="{p}">Ranks {part[0]["rank"]:,}–{part[-1]["rank"]:,}</a></li>' for p,part in chunks)
 top=[]
 for r in rows[:25]:
  addr=_esc(r['address'])
  attr=' · '.join(x for x in (r['address_type'],r['label']) if x)
  top.append(f'<tr><th scope="row">{r["rank"]:,}</th><td><a href="https://mempool.space/address/{addr}">{addr}</a><br>{_esc(attr)}</td><td>{btc(r["balance_sats"])} BTC</td><td>{event_cell(r["last_received"])}</td><td>{event_cell(r["last_spent"])}</td></tr>')
 return ('<details class="rank-directory"><summary>Static rank index and top 25</summary><h2 id="rank-index-heading">Browse the full list by rank</h2>'
 '<p>Every address on the list is also published as static pages that need no JavaScript. '
 f'<a href="data.html">Dataset, field definitions and methodology</a>.</p><ol>{links}</ol>'
 '<h2>Top 25 Bitcoin addresses</h2><div class="rank-preview-table" tabindex="0" role="region" aria-label="Top 25 Bitcoin addresses"><table><thead><tr><th scope="col">Rank</th><th scope="col">Address</th>'
 '<th scope="col">Balance</th><th scope="col">Last received</th><th scope="col">Last spent</th></tr></thead>'
 f'<tbody>{"".join(top)}</tbody></table></div></details>')
src_links=', '.join(f'<a href="{_esc(data["sources"][source], quote=True)}">{_esc(source)}</a>' for source in data['candidate_source_counts'] if source in data['sources'])
method_sources='Candidate sources: '+src_links+'.' if src_links else ''
page=(root/'site.html').read_text().replace('%%COUNT%%',f'{count:,}').replace('%%CSV_FIELDS%%',snap(list(items[0]))).replace('%%DATA%%',snap(data)).replace('%%SEO%%',metadata).replace('%%DATASET%%',structured(data)).replace('%%RANKINDEX%%',rankindex(data)).replace('%%CANDIDATES%%',f'{data["candidates_checked"]:,}').replace('%%METHOD_SOURCES%%',method_sources).replace('%%HEIGHT%%',f'{snapshot_height(data):,}').replace('%%TOTAL%%',btc(data['total_sats'])+' BTC').replace('%%UNSPENT%%',f'{sum(not r["ever_spent"] for r in rows):,}').replace('%%MIN%%',btc(rows[-1]['balance_sats'])+' BTC')
(docs/'bitcoin-rich-list.csv').write_bytes(buf.getvalue().encode())
(docs/'index.html').write_text(page)
generate(docs,data)
print(len(rows),sum(r['ever_spent'] for r in rows),sum(not r['ever_spent'] for r in rows))
