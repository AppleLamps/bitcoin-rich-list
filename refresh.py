#!/usr/bin/env python3
"""Build a dated, Esplora-checked Top 10000 snapshot (standard library only)."""
import argparse
import concurrent.futures as cf,datetime as dt,hashlib,html,json,re,urllib.request
from activity import HOSTS,get as explorer_get,analyze
from pathlib import Path
ROOT=Path(__file__).resolve().parent
CHAIN='https://chainquery.com/lists/rich-list'
COINLORE='https://www.coinlore.com/coin/bitcoin/richlist/100'
SOCHAIN="https://sochain.com/btc/rich-list"
SATOSHIBENCH="https://data.satoshibench.com/snapshots/rich-list.json"
RANK_LIMIT=10000
SOURCE_DEPTH=10000
SOCHAIN_DEPTH=1000
PRICE_URL='https://api.coinbase.com/v2/prices/BTC-USD/spot'
ADDR=r'(?:bc1[ac-hj-np-z02-9]{25,60}|[13][1-9A-HJ-NP-Za-km-z]{25,34})'
def get(u, timeout=12):
 with urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'BitcoinRichListSnapshot/1.0 (public address balances)'}),timeout=timeout) as r:
  return r.read().decode()
def parse_chain(s):
 result={}
 for chunk in re.findall(r'<tr[^>]+data-rich-search="[^"]*"[^>]*>([\s\S]*?)</tr>',s):
  a=re.search(r'href="/address/('+ADDR+r')"',chunk)
  label=re.search(r'<span class="badge bg-light text-dark border">([^<]+)',chunk)
  if a:result[a[1]]=html.unescape(label[1]).strip() if label else ''
 if len(result)!=100:raise RuntimeError(f'Expected 100 ChainQuery addresses, found {len(result)}')
 return result
def art(s):
 return 'Taproot' if s.startswith('bc1p') else 'SegWit' if s.startswith('bc1q') else 'P2SH' if s.startswith('3') else 'Legacy'
def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--source-dir',type=Path,help="Read saved source responses (chainquery.html, coinlore.html, sochain-1.html through sochain-10.html, satoshibench.json)")
 parser.add_argument('--balance-cache',type=Path,help='Resume a verification run without losing successful explorer checks')
 parser.add_argument('--out-dir',type=Path,default=ROOT/'docs',help='Snapshot output directory')
 parser.add_argument('--warm-activity',type=Path,help='Address snapshot used to select candidates for concurrent activity checks')
 parser.add_argument('--activity-cache',type=Path,help='Activity output directory for combined verification')
 parser.add_argument('--previous',type=Path,help='Reuse unchanged activity sides from this previous snapshot')
 args=parser.parse_args()
 if args.warm_activity and not args.activity_cache:parser.error('--warm-activity requires --activity-cache')
 def source(name,url):
  return (args.source_dir/name).read_text() if args.source_dir else get(url,timeout=25)
 labels=parse_chain(source('chainquery.html',CHAIN))
 extra=set(re.findall(r'(?<![A-Za-z0-9])'+ADDR+r'(?![A-Za-z0-9])',source('coinlore.html',COINLORE)))
 if len(extra)<95:raise RuntimeError(f'Not enough CoinLore addresses ({len(extra)})')
 soc=set();skipped_sochain=0
 for page in range(1,SOCHAIN_DEPTH//100+1):
  s=source(f'sochain-{page}.html',SOCHAIN+(f'?page={page}' if page>1 else ''))
  cells=re.findall(r'<td class="n">([0-9,]+)</td>\s*<td class="a">([\s\S]*?)</td>',s)
  if [int(r.replace(',','')) for r,_ in cells]!=list(range(100*(page-1)+1,100*page+1)):
   raise RuntimeError(f'Incomplete SoChain page {page}')
  for rank,cell in cells:
   found=re.search(r'href="/btc/address/('+ADDR+r')"',cell)
   if found:soc.add(found[1]);continue
   if not re.fullmatch(r'\s*<span[^>]*>\s*</span>\s*',cell):
    raise RuntimeError(f'Unexpected SoChain address cell at rank {rank}')
   skipped_sochain+=1
 if len(soc)+skipped_sochain!=SOCHAIN_DEPTH:raise RuntimeError("Duplicate SoChain addresses")
 sat=json.loads(source('satoshibench.json',SATOSHIBENCH))
 entries=sat['entries'][:SOURCE_DEPTH]
 bench={r['address'] for r in entries}
 if [r['rank'] for r in entries]!=list(range(1,SOURCE_DEPTH+1)) or len(bench)!=SOURCE_DEPTH or not all(re.fullmatch(ADDR,a) for a in bench):
  raise RuntimeError("Incomplete SatoshiBench candidates")
 warm={}
 if args.warm_activity:
  warm={r['address']:r for r in json.loads(args.warm_activity.read_text())['addresses']}
  if len(warm)!=RANK_LIMIT or not all(re.fullmatch(ADDR,a) for a in warm):raise RuntimeError("Invalid warm candidate snapshot")
  args.activity_cache.mkdir(exist_ok=True,parents=True)
 old=json.loads(args.previous.read_text()) if args.previous else None
 previous={r['address']:r for r in old['addresses']} if old else {}
 candidates=sorted(set(labels)|extra|soc|bench|set(warm),key=lambda a:(a not in warm,a in previous,warm.get(a,{}).get('rank',100000),a))
 cache=args.balance_cache
 if cache:cache.mkdir(exist_ok=True,parents=True)
 def balance(a):
  file=cache/(a+'.json') if cache else None
  if file and file.exists():return json.loads(file.read_text()),None
  pref=1+int(hashlib.sha256(a.encode()).hexdigest(),16)%(len(HOSTS)-1)
  r,i=explorer_get('address/'+a,pref)
  stats=r['chain_stats']
  if r['address']!=a:raise RuntimeError('Address mismatch: '+a)
  sats=stats['funded_txo_sum']-stats['spent_txo_sum']
  if type(sats) is not int or sats<0:raise RuntimeError('Invalid balance: '+a)
  row=dict(address=a,balance_sats=sats,label=labels.get(a) or None,address_type=art(a),balance_source=HOSTS[i].split('/')[2],balance_checked_utc=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'))
  if file:file.write_text(json.dumps(row)+'\n')
  return row,(r,i)
 tip_start=int(explorer_get('blocks/tip/height',1,plain=True)[0])
 started=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
 stable_height=min(tip_start,old['activity_observed_tip'])-12 if old else -1
 rows=[];pending=candidates;activity_jobs={}
 with cf.ThreadPoolExecutor(max_workers=12) as history:
  for attempt in range(3):
   misses=[]
   with cf.ThreadPoolExecutor(max_workers=12) as ex:
    jobs={ex.submit(balance,a):a for a in pending}
    for job in cf.as_completed(jobs):
     a=jobs[job]
     try:row,stats_response=job.result();rows.append(row)
     except (RuntimeError,ValueError,KeyError) as e:
      misses.append(a);print(e,flush=True)
      continue
     if a in warm:
      f=history.submit(analyze,a,args.activity_cache,previous,stable_height,stats_response);activity_jobs[f]=a
     if len(rows)%50==0:print(f"{len(rows)}/{len(candidates)} balances checked",flush=True)
   if not misses:break
   pending=misses
  if misses:raise RuntimeError(f'Missing {len(misses)} verified balances: {misses}')
  for n,f in enumerate(cf.as_completed(activity_jobs),1):
   try:f.result()
   except Exception as e:print('ACTIVITY ERROR',activity_jobs[f],e,flush=True)
   if n%100==0:print(n,'/',len(activity_jobs),'activity checks collected',flush=True)
 tip_end=int(explorer_get('blocks/tip/height',1,plain=True)[0])
 quote=json.loads(get(PRICE_URL,timeout=15))['data']
 if quote['base']!='BTC' or quote['currency']!='USD':raise RuntimeError('Invalid Coinbase quote')
 price=float(quote['amount'])
 if not 0<price<1e8:raise RuntimeError('Invalid BTC/USD price')
 price_utc=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
 rows.sort(key=lambda r:(-r['balance_sats'],r['address']))
 rows=rows[:RANK_LIMIT]
 if len(rows)!=RANK_LIMIT or rows[-1]['balance_sats']<=0:raise RuntimeError('Invalid ranking')
 rows=[dict(rank=i,**r) for i,r in enumerate(rows,1)]
 snapshot={'schema_version':1,'snapshot_utc':dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'),'started_utc':started,'observed_tip_start':tip_start,'observed_tip_end':tip_end,'candidates_checked':len(candidates),'candidate_source_counts':{'ChainQuery':len(labels),'CoinLore':len(extra),'SoChain':len(soc),'SatoshiBench':len(bench),**({'OpenBitcoin':len(warm)} if warm else {})},'sochain_blank_address_rows_excluded':skipped_sochain,'satoshibench_candidate_height':sat['height'],'total_sats':sum(r['balance_sats'] for r in rows),'price_usd':price,'price_utc':price_utc,'price_source':'Coinbase spot','sources':{'ChainQuery':CHAIN,'CoinLore':COINLORE,'SoChain':SOCHAIN,**{f'SoChain page {n}':SOCHAIN+f'?page={n}' for n in range(2,SOCHAIN_DEPTH//100+1)},'SatoshiBench':SATOSHIBENCH,**({'OpenBitcoin':'https://openbitcoin.com/rich-list'} if warm else {}),'Mempool.space':'https://mempool.space/docs/api/rest','Blockstream':'https://github.com/Blockstream/esplora/blob/master/API.md','BTCScan':'https://btcscan.org/','Emzy Esplora':'https://mempool.emzy.de/api/','Bitaroo Esplora':'https://mempool.bitaroo.net/api/','Coinbase spot':PRICE_URL},'addresses':rows}
 out=args.out_dir;out.mkdir(parents=True,exist_ok=True)
 (out/'snapshot.json').write_text(json.dumps(snapshot,indent=2)+'\n')
 print(f'Verified {len(candidates)} candidates at tips {tip_start}–{tip_end}. Ranked {RANK_LIMIT} addresses, {snapshot["total_sats"] / 1e8:,.8f} BTC.')
if __name__=='__main__':main()
