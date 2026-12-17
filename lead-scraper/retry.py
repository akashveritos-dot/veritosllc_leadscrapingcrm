"""Re-visit sites that failed on connection (http-only or www-only); replaces their record in crawl.jsonl."""
import json,asyncio,aiohttp,re,crawl
R=[json.loads(l) for l in open('crawl.jsonl',encoding='utf-8')]
bad=[r for r in R if not r['ok'] and not r.get('retried') and r.get('err') in('ClientConnectorDNSError','ClientConnectorCertificateError','ClientConnectorSSLError','ClientConnectorError','TimeoutError','ServerDisconnectedError','ClientOSError','UnicodeDecodeError','LookupError')]
async def go():
    sem=asyncio.Semaphore(25); n=0
    async with aiohttp.ClientSession(headers={'User-Agent':crawl.UA},max_field_size=32768,max_line_size=32768) as s:
        async def f(r):
            nonlocal n
            d=crawl.domain(r['website'])
            for u in(f'https://www.{d}/',f'http://{d}/'):
                c={k:r[k] for k in('id','group','name','lat','lon','tags')}|{'website':u}
                x=await crawl.one(s,sem,c,keep=True)
                if x['ok']: n+=1; r.clear(); r.update(x); break
            r['retried']=True
        await asyncio.gather(*map(f,bad))
    print('retried',len(bad),'recovered',n)
asyncio.run(go())
json_lines='\n'.join(json.dumps(r,ensure_ascii=False) for r in R)+'\n'
open('crawl.jsonl','w',encoding='utf-8').write(json_lines)
