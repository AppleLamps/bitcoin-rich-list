#!/usr/bin/env python3
"""Build a dated, Esplora-checked Top 100 snapshot (standard library only)."""
import concurrent.futures as cf,csv,datetime as dt,html,json,re,sys,time,threading,urllib.error,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parent
CHAIN='https://chainquery.com/lists/rich-list'
COINLORE='https://www.coinlore.com/coin/bitcoin/richlist/100'
SOCHAIN="https://sochain.com/btc/rich-list"
API='https://mempool.space/api/'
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
 labels=parse_chain(Path(sys.argv[2]).read_text() if len(sys.argv)>2 else get(CHAIN))
 supplement=Path(sys.argv[1]) if len(sys.argv)>1 else None
 if supplement:
  extra={a for a in supplement.read_text().split() if re.fullmatch(ADDR,a)}
 else:
  # A failed secondary source never produces an understated or misleading publish.
  extra=set(re.findall(r'(?<![A-Za-z0-9])'+ADDR+r'(?![A-Za-z0-9])',get(COINLORE)))
 if len(extra)<95:raise RuntimeError(f'Not enough secondary-source addresses ({len(extra)})')
 soc=set(re.findall(r'<td class="a">\s*<a href="/btc/address/('+ADDR+r')"',get(SOCHAIN)))
 if len(soc)<100:raise RuntimeError("SoChain candidate table incomplete")
 candidates=sorted(set(labels)|extra|soc)
 lock=threading.Lock();last=0
 def balance(a):
  nonlocal last
  for i in range(3):
   with lock:
    time.sleep(max(0,last+.20-time.monotonic()));last=time.monotonic()
   try:
    host=API if i==0 else "https://blockstream.info/api/" if i==1 else "https://btcscan.org/api/"
    r=json.loads(get(host+'address/'+a,timeout=8)); stats=r['chain_stats']
    assert r['address']==a 
    sats=stats['funded_txo_sum']-stats['spent_txo_sum'];assert isinstance(sats,int) and sats>=0
    return dict(address=a,balance_sats=sats,label=labels.get(a,'') or None,address_type=art(a),balance_source={'mempool.space':'Mempool.space','blockstream.info':'Blockstream','btcscan.org':'BTCScan'}[host.split('/')[2]],balance_checked_utc=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'))
   except urllib.error.HTTPError as e:
    if e.code==429:
     with lock:last=max(last,time.monotonic()+int(e.headers.get('Retry-After',30)))
    elif e.code not in (403,500,502,503,504):raise
    if i==2:raise
   except (TimeoutError,urllib.error.URLError):
    if i==2:raise
 tip_start=int(get(API+'blocks/tip/height'))
 started=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
 with cf.ThreadPoolExecutor(max_workers=10) as ex:
  jobs=[ex.submit(balance,a) for a in candidates]
  rows=[]
  for job in cf.as_completed(jobs):
   rows.append(job.result())
   if len(rows)%20==0:print(f"{len(rows)}/{len(candidates)} checked",flush=True)
 tip_end=int(get(API+'blocks/tip/height'))
 price=json.loads(get(API+'v1/prices'))
 rows.sort(key=lambda r:(-r['balance_sats'],r['address']))
 rows=rows[:100]
 if len(rows)!=100 or rows[-1]['balance_sats']<=0:raise RuntimeError('Invalid ranking')
 rows=[dict(rank=i,**r) for i,r in enumerate(rows,1)]
 snapshot={'schema_version':1,'snapshot_utc':dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'),'started_utc':started,'observed_tip_start':tip_start,'observed_tip_end':tip_end,'candidates_checked':len(candidates),'candidate_source_counts':{'ChainQuery':len(labels),'CoinLore':len(extra),'SoChain':len(soc)},'total_sats':sum(r['balance_sats'] for r in rows),'price_usd':price['USD'],'price_utc':dt.datetime.fromtimestamp(price['time'],dt.timezone.utc).isoformat(timespec='seconds'),'sources':{'ChainQuery':CHAIN,'CoinLore':COINLORE,'SoChain':SOCHAIN,'Mempool.space':'https://mempool.space/docs/api/rest','Blockstream fallback':'https://github.com/Blockstream/esplora/blob/master/API.md','BTCScan fallback':'https://btcscan.org/'},'addresses':rows}
 out=ROOT/'docs';out.mkdir(exist_ok=True)
 (out/'snapshot.json').write_text(json.dumps(snapshot,indent=2)+'\n')
 with (out/'bitcoin-rich-list.csv').open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
 print(f'Verified {len(candidates)} candidates at tips {tip_start}–{tip_end}. Ranked 100 addresses, {snapshot["total_sats"] / 1e8:,.8f} BTC.')
if __name__=='__main__':main()
