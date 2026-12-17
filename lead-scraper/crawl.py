"""Visit each company's own site (robots.txt respected) -> crawl.jsonl (resumable)."""
import asyncio, aiohttp, json, re, glob, os, sys, time
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser
from bs4 import BeautifulSoup

UA = 'business-research-script/1.0'
EMAIL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._%+-]*@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.(?:com|net|org|us|biz|co|io|law|info|health|care|construction|realestate|agency|group|tech|legal|cpa|homes|miami)\b", re.I)
PHONE = re.compile(r"(?<!\d)(?:\+?1[\s.-]?)?\(?([2-9]\d{2})\)?[\s.-]?([2-9]\d{2})[\s.-]?(\d{4})(?!\d)")
FLADDR = re.compile(r"\b(?:FL|Florida)\.?,?\s+(3[234]\d{3})\b")
TITLE = r"(?:Founder\s*(?:&|and|/|,)\s*(?:CEO|President|Owner)|Co-?Founder|Founder|Owner\s*(?:&|and|/)\s*\w+|Owner|Chief Executive Officer|CEO|President\s*(?:&|and|/)\s*CEO|Managing Partner|Managing Broker|President)"
NAME = r"([A-Z][a-z]+(?:\s+[A-Z]\.?)?\s+(?:(?:Di|De|Del|La|Van|Von|St\.)\s)?(?:Mc|Mac|De|O')?[A-Z][a-z]{2,})"
P1 = re.compile(NAME + r"(?:,?\s+(?:PE|CPA|MD|DDS|DMD|Esq|Jr|Sr|AIA|P\.E\.)\.?)*\s*(?:\||,|-|–|—|\()\s*(?:the\s+)?(" + TITLE + r")\b")
P2 = re.compile(r"\b(" + TITLE + r")\s*(?::|,|-|–|—|\|)\s*" + NAME)
P3 = re.compile(r"(?:founded|owned|started|established)(?:\s+and\s+operated)?(?:\s+in\s+\d{4})?\s+by\s+" + NAME)
BAD = set("""Vice Our The About Contact Meet Home Read Learn More Your Business Company Services Real Estate Florida Miami Tampa Orlando South North West East
Central Palm Beach Construction Property Management Group Team Office Law Health Medical Dental Center Past Former Assistant Senior Project General Sales Operations
Board Executive Director President Manager Owner Founder Chief Officer Partner View Profile Full Bio Get Free Quote Call Email Send Message United States Insurance
Financial Marketing Design Engineering Customer Family Local Small New Best Why Click Here With And For From Click Broker Agent Realtor Licensed Certified Attorney
Doctor Saint Fort Lake County City Street Avenue Road National American Association Award Staff Leadership Job Function Title Industry Welcome Dear Hello Message Since Legal Trial Personal Injury Accident Human Resources Read""".split())
NEED = re.compile(r"customer portal|client portal|patient portal|client login|customer login|patient login|request a quote|get a quote|free estimate|track (?:your )?(?:shipment|order)|book (?:an )?appointment|schedule (?:an )?appointment|request (?:an )?appointment|pay online|pay (?:my )?bill|add to cart|shop now|download (?:our|the) app|tenant portal|owner portal|employee portal|fax|print (?:and|&) (?:fill|complete)|download (?:and|&) (?:fill|complete)|new patient forms|rental application|maintenance request|multiple locations|our locations|service request", re.I)
TECH = {'Shopify': 'cdn.shopify.com', 'WooCommerce': 'woocommerce', 'HubSpot': 'js.hs-scripts', 'AppFolio': 'appfolio.com', 'Buildium': 'managebuilding.com',
        'ServiceTitan': 'servicetitan', 'Housecall Pro': 'housecallpro', 'Jobber': 'getjobber', 'Salesforce': 'salesforce.com', 'Zoho': 'zoho', 'Clio': 'clio.com', 'Zocdoc': 'zocdoc'}


def domain(u):
    return urlparse(u if '//' in u else 'http://' + u).netloc.lower().split(':')[0].removeprefix('www.')


def founder(text):
    for rx, n, t in ((P1, 1, 2), (P2, 2, 1), (P3, 1, None)):
        for m in rx.finditer(text):
            name = ' '.join(m.group(n).split())
            if not (set(name.replace('.', '').split()) & BAD) and 'Vice' not in text[max(0, m.start(t or n) - 8):m.start(t or n)]:
                return name, (' '.join(m.group(t).split()) if t else 'Founder'), ' '.join(text[max(0, m.start() - 60):m.end() + 60].split())
    return None


async def get(s, u):
    async with s.get(u, timeout=aiohttp.ClientTimeout(total=18), ssl=True) as r:
        if r.status != 200 or 'html' not in r.headers.get('content-type', ''):
            return None, r.status, str(r.url)
        return (await r.content.read(2_500_000)).decode(r.charset or 'utf-8', 'replace'), 200, str(r.url)


async def one(s, sem, c, keep=False):
    async with sem:
        out = dict(c, ok=False, pages=[])
        try:
            u = c['website'] if '//' in c['website'] else 'https://' + c['website']
            u = u if keep else re.sub(r'^http://', 'https://', u)
            rp = RobotFileParser()
            try:
                async with s.get(urljoin(u, '/robots.txt'), timeout=aiohttp.ClientTimeout(total=8)) as r:
                    rp.parse((await r.text(errors='replace')).splitlines() if r.status == 200 else [])
            except Exception:
                rp.parse([])
            if not rp.can_fetch(UA, u):
                return dict(out, err='robots')
            h, st, final = await get(s, u)
            if not h:
                return dict(out, err=f'http {st}')
            out.update(ok=True, final=final, dom=domain(final))
            todo, emails, phones, texts = [(final, h)], {}, [], []
            soup = BeautifulSoup(h, 'lxml')
            out['title'] = (soup.title.get_text(' ', strip=True) if soup.title else '')[:160]
            d = soup.find('meta', attrs={'name': 'description'}) or soup.find('meta', property='og:description')
            out['desc'] = ' '.join((d.get('content') or '').split())[:400] if d else ''
            links = []
            for a in soup.find_all('a', href=True):
                l = urljoin(final, a['href']).split('#')[0]
                k = (a.get_text(' ') + ' ' + urlparse(l).path).lower()
                if domain(l) == out['dom'] and l not in links and re.search(r'contact|about|team|leadership|staff|our-story|who-we|management|founder|owner|attorneys|meet', k):
                    links.append(l)
            links.sort(key=lambda l: 0 if 'contact' in l.lower() else 1 if 'about' in l.lower() else 2)
            for l in links[:5]:
                if rp.can_fetch(UA, l):
                    await asyncio.sleep(.5)
                    try:
                        ph, _, f2 = await get(s, l)
                        if ph: todo.append((f2, ph))
                    except Exception:
                        pass
            sig, tech = set(), set()
            for pu, ph in todo:
                sp = BeautifulSoup(ph, 'lxml')
                low = ph.lower()
                tech |= {k for k, v in TECH.items() if v in low}
                for a in sp.find_all('a', href=True):
                    hr = a['href']
                    if hr.lower().startswith('mailto:'):
                        for e in EMAIL.findall(hr): emails.setdefault(e.lower(), pu)
                    elif hr.lower().startswith('tel:'):
                        phones += [''.join(m) for m in PHONE.findall(hr)]
                    elif 'linkedin.com/company' in hr: out.setdefault('linkedin', hr)
                for t in sp(['script', 'style', 'noscript']): t.decompose()
                t = ' '.join(sp.get_text(' | ').split())
                t = re.sub(r'(\| )+', '| ', t)
                for e in EMAIL.findall(t): emails.setdefault(e.lower(), pu)
                phones += [''.join(m) for m in PHONE.findall(t)]
                sig |= {x.lower() for x in NEED.findall(t)}
                texts.append(t)
                out['pages'].append(pu)
                if not out.get('founder'):
                    f = founder(t)
                    if f: out['founder'] = f + (pu,)
            full = ' '.join(texts)
            out.update(emails=emails, phones=list(dict.fromkeys(phones))[:6], signals=sorted(sig), tech=sorted(tech),
                       flzip=FLADDR.findall(full)[:5], text=texts[0][:900])
        except Exception as e:
            out['err'] = type(e).__name__
        return out


async def main(limit=None):
    cands, seen = [], set()
    for fn in sorted(glob.glob('osm_*.json')):
        for x in json.load(open(fn)):
            t = x['tags']; w = (t.get('website') or t.get('contact:website')).split(';')[0].strip()
            d = domain(w)
            if not d or d in seen: continue
            seen.add(d); c = x.get('center', x)
            cands.append(dict(id=f"{x['type']}/{x['id']}", group=fn[4:-5], name=t['name'], website=w, lat=c.get('lat'), lon=c.get('lon'), tags=t))
    cnt = {}
    for fn in glob.glob('osm_*.json'):
        for x in json.load(open(fn)):
            d = domain((x['tags'].get('website') or x['tags'].get('contact:website')).split(';')[0]); cnt[d] = cnt.get(d, 0) + 1
    SKIPOFF = {'government', 'political_party', 'diplomatic', 'religion', 'association', 'ngo', 'foundation', 'charity', 'union', 'educational_institution', 'it',
               'telecommunication', 'politician', 'visa', 'administrative', 'quango', 'newspaper', 'university', 'coworking', 'vacant', 'water_utility', 'military'}
    c2 = [c for c in cands if cnt[domain(c['website'])] <= 4 and not any(k.startswith('brand') for k in c['tags'])
          and c['tags'].get('office') not in SKIPOFF and c['tags'].get('operator:type') not in ('government', 'public')
          and not re.search(r'facebook|instagram|linkedin|yelp|google\.|\.gov|\.edu|\.mil|statefarm|allstate|farmers|edwardjones|hrblock|remax|coldwell|kw\.com|century21|\.fl\.us|fl\.us', domain(c['website']))]
    done = set()
    if os.path.exists('crawl.jsonl'):
        done = {json.loads(l)['id'] for l in open('crawl.jsonl', encoding='utf-8')}
    todo = [c for c in c2 if c['id'] not in done][:limit]
    print('unique sites', len(cands), 'eligible', len(c2), 'todo', len(todo), flush=True)
    sem = asyncio.Semaphore(50); n = ok = 0; t0 = time.time()
    async with aiohttp.ClientSession(headers={'User-Agent': UA}, connector=aiohttp.TCPConnector(limit=80), max_field_size=32768, max_line_size=32768) as s:
        with open('crawl.jsonl', 'a', encoding='utf-8') as f:
            for fut in asyncio.as_completed([asyncio.create_task(one(s, sem, c)) for c in todo]):
                r = await fut; n += 1; ok += r['ok']
                f.write(json.dumps(r, ensure_ascii=False) + '\n'); f.flush()
                if n % 200 == 0: print(n, 'ok', ok, f'{time.time()-t0:.0f}s', flush=True)
    print('done', n, 'ok', ok)

if __name__ == '__main__':
    assert founder('Meet John Smith, Owner of the shop')[0] == 'John Smith'
    assert founder('Jane Doe, Vice President') is None
    assert founder('Our Team | President') is None
    asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else None))
