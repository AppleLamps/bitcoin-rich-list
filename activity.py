#!/usr/bin/env python3
"""Collect verified latest confirmed address receipts/spends; resumable per-address."""
import argparse, concurrent.futures as cf, datetime as dt, hashlib, json, re, subprocess, threading, time
from pathlib import Path
ROOT=Path(__file__).resolve().parent
HOSTS=['https://mempool.space/api/','https://btcscan.org/api/','https://mempool.emzy.de/api/','https://mempool.bitaroo.net/api/','https://blockstream.info/api/']
LOCK=[threading.Lock() for _ in HOSTS]; NEXT=[0.0]*len(HOSTS)
stamp=lambda:dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
def get(path,i0,plain=False):
 for k in range(15):
  i=(i0+k)%len(HOSTS)
  with LOCK[i]:
   delay=max(0,NEXT[i]-time.monotonic())
   if delay<=2:
    time.sleep(delay); NEXT[i]=time.monotonic()+.75
   else:
    # If all mirrors asked us to wait, sleep instead of burning retries.
    earliest=min(NEXT)-time.monotonic()
    if earliest>0:time.sleep(min(earliest,8))
    continue
  p=subprocess.run(['curl','-sSL','--max-time','14','-w','\n%{http_code}',HOSTS[i]+path],capture_output=True,text=True)
  if p.returncode:continue
  data,status=p.stdout.rsplit('\n',1)
  if status=='200':
   try:return (data.strip() if plain else json.loads(data)),i
   except ValueError:continue
  if status=='429':
   with LOCK[i]:NEXT[i]=max(NEXT[i],time.monotonic()+35)
  if k>=3:time.sleep(2.5)
 raise RuntimeError('No successful explorer response for '+path)
def event(tx):
 s=tx['status']; assert s['confirmed'] and re.fullmatch('[0-9a-f]{64}',tx['txid'])
 return dict(utc=dt.datetime.fromtimestamp(s['block_time'],dt.timezone.utc).isoformat(timespec='seconds'), height=s['block_height'],txid=tx['txid'])
def sides(tx,a):
 return (any(p.get('scriptpubkey_address')==a for p in tx['vout']),
         any((t.get('prevout') or {}).get('scriptpubkey_address')==a for t in tx['vin']))
def analyze(a,cache,previous,stable_height,stats_response=None):
 f=cache/(a+'.json')
 if f.exists():return json.loads(f.read_text())
 pref=int(hashlib.sha256(a.encode()).hexdigest(),16)%len(HOSTS)
 p,i=stats_response if stats_response is not None else get('address/'+a,pref)
 assert p['address']==a
 s=p['chain_stats'];fcount=s['funded_txo_count'];scount=s['spent_txo_count'];assert fcount>0 and scount>=0
 old=previous.get(a)
 # A side's cumulative count can only grow on a common chain. Reuse
 # previously verified events for unchanged sides well below the old tip.
 def unchanged(count_key,event_key,count):
  if not old or old[count_key]!=count:return False
  event=old[event_key]
  return (event is None and count==0) or (event is not None and event['height']<=stable_height)
 same_receipt=unchanged('confirmed_outputs_received','last_received',fcount)
 same_spend=unchanged('confirmed_outputs_spent','last_spent',scount)
 found=[old['last_received'] if same_receipt else None,old['last_spent'] if same_spend else None]
 cursor='';samples=0;seen=set();hprev=10**9
 while not (found[0] and (found[1] or not scount)):
  txs,i=get('address/'+a+'/txs/chain'+('/'+cursor if cursor else ''),i)
  assert isinstance(txs,list) and txs,(a,cursor,'history incomplete')
  samples+=1
  for tx in txs:
   x=event(tx); assert x['height']<=hprev and x['txid'] not in seen,(a,x['txid'])
   hprev=x['height'];seen.add(x['txid'])
   for j,matched in enumerate(sides(tx,a)):
    if matched and found[j] is None:found[j]=x
   if found[0] and (found[1] or not scount):break
  if found[0] and (found[1] or not scount):break
  cursor=txs[-1]['txid']
  if samples>=300:raise RuntimeError('History scan exceeded 300 pages: '+a)
 assert bool(found[1])==bool(scount),(a,scount)
 r={'address':a,'ever_spent':scount>0,'confirmed_outputs_received':fcount,'confirmed_outputs_spent':scount,'last_received':found[0],'last_spent':found[1],'activity_checked_utc':stamp(),'activity_source':HOSTS[i].split('/')[2],'history_pages_checked':samples}
 if same_receipt or same_spend:r['activity_revalidated_from_utc']=old['activity_checked_utc']
 f.write_text(json.dumps(r)+'\n')
 return r
def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('cache',type=Path,nargs='?',default=ROOT/'activity-cache')
 parser.add_argument('--previous',type=Path,help='Revalidate unchanged confirmed activity from an earlier snapshot')
 args=parser.parse_args()
 cache=args.cache
 previous={};stable_height=-1
 if args.previous:
  old=json.loads(args.previous.read_text())
  tip,_=get('blocks/tip/height',1,plain=True)
  stable_height=min(int(tip),old['activity_observed_tip'])-12
  previous={r['address']:r for r in old['addresses']}
 cache.mkdir(exist_ok=True,parents=True)
 path=ROOT/'docs'/'snapshot.json'; d=json.loads(path.read_text());a=[r['address'] for r in d['addresses']]
 res={}; errors={}
 with cf.ThreadPoolExecutor(max_workers=8) as ex:
  fut={ex.submit(analyze,k,cache,previous,stable_height):k for k in a}
  for n,f in enumerate(cf.as_completed(fut),1):
   k=fut[f]
   try:res[k]=f.result()
   except Exception as e:errors[k]=str(e);print('ERROR',k,str(e),flush=True)
   if n%10==0:print(n,'/',len(a),'checked;',len(errors),'errors',flush=True)
 if errors:raise RuntimeError(json.dumps(errors))
 tip,i=get('blocks/tip/height',1,plain=True)
 for row in d['addresses']:row.update({k:v for k,v in res[row['address']].items() if k!='address'})
 d['activity_snapshot_utc']=max(x['activity_checked_utc'] for x in res.values());d['activity_started_utc']=min(x['activity_checked_utc'] for x in res.values())
 d['activity_observed_tip']=int(tip);d['schema_version']=2
 path.write_text(json.dumps(d,indent=2)+'\n')
 print('done',len(res),'never spent',sum(not x['ever_spent'] for x in res.values()),'max pages',max(x['history_pages_checked'] for x in res.values()),flush=True)
if __name__=='__main__':main()
