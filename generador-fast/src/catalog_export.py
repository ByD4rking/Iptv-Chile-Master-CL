#!/usr/bin/env python3
"""Export only verified and authorized FAST HLS sources from the master catalog."""
import json, os, re, tempfile
from pathlib import Path
from urllib.parse import parse_qsl, urlparse
ROOT=Path(__file__).resolve().parents[1]
DATABASE=ROOT/'catalogs'/'catalog.json'
SOURCES=ROOT/'sources'
ALLOWED={'public_official','partner_authorized','redistribution_permitted'}
SENSITIVE={'token','access_token','auth','authorization','key','api_key','apikey','session','signature','sig','jwt','expires'}
SAFE_ID=re.compile(r'^[a-z0-9_-]+$')
def safe_hls(url):
    if not isinstance(url,str): return False
    p=urlparse(url)
    if p.scheme!='https' or not p.hostname or p.username or p.password or not p.path.lower().endswith('.m3u8'): return False
    return not any(k.lower() in SENSITIVE for k,_ in parse_qsl(p.query,keep_blank_values=True))
def atomic_write(path, content):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=path.name+'.',dir=path.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8',newline='\n') as f: f.write(content)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
def export(database=DATABASE,sources=SOURCES):
    data=json.loads(database.read_text(encoding='utf-8'))
    if data.get('schema_version')!=1 or not isinstance(data.get('records'),list): raise ValueError('Invalid FAST master catalog')
    grouped={}; seen=set()
    for r in data['records']:
        provider=r.get('provider','')
        if not isinstance(provider,str) or not SAFE_ID.fullmatch(provider): continue
        for s in r.get('playback_sources',[]):
            if not isinstance(s,dict) or s.get('status')!='verified' or s.get('authorization') not in ALLOWED or s.get('format')!='hls' or not safe_hls(s.get('url')): continue
            key=(provider,r.get('provider_channel_id',''),s['url'])
            if key in seen: continue
            seen.add(key)
            countries=sorted({c for c in r.get('countries',[]) if isinstance(c,str) and re.fullmatch(r'[A-Z]{2}',c)})
            genres=r.get('genres',[]); genre=next((g.strip() for g in genres if isinstance(g,str) and g.strip()),'FAST')
            grouped.setdefault(provider,[]).append({'name':r.get('name',''),'url':s['url'],'logo':r.get('logo_url',''),'group_title':'FAST | '+genre,'language':','.join(r.get('languages',[])),'region':','.join(countries),'countries':countries,'tvg_id':r.get('provider_channel_id',''),'status':'verified','authorization':s['authorization'],'source_url':s.get('source_url','')})
    sources.mkdir(parents=True,exist_ok=True)
    ids={p.name for p in sources.iterdir() if p.is_dir() and SAFE_ID.fullmatch(p.name)} | set(grouped)
    total=0
    for provider in sorted(ids):
        rows=grouped.get(provider,[]); rows.sort(key=lambda x:(x['name'].casefold(),x['region'],x['url']))
        atomic_write(sources/provider/'channels.json',json.dumps(rows,ensure_ascii=False,indent=2)+'\n'); total+=len(rows)
    return total,len(ids)
def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--database',type=Path,default=DATABASE); p.add_argument('--sources',type=Path,default=SOURCES); a=p.parse_args()
    count,providers=export(a.database,a.sources); print(f'FAST: {count} verified/authorized streams exported for {providers} providers.'); return 0
if __name__=='__main__': raise SystemExit(main())
