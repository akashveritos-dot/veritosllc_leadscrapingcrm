"""Florida companies from the US DOT Company Census (public FMCSA data) -> verify website from email domain -> dot_leads.tsv"""
import requests,re,json,os,sys,asyncio,aiohttp,csv,collections,time
from urllib.parse import quote_plus
import crawl,build
FREE=build.FREE|{'me.com','mac.com','yahoo.es','hotmail.es','outlook.es','mail.com','protonmail.com','proton.me','rocketmail.com','cox.net','tampabay.rr.com','cfl.rr.com','embarqmail.com','centurylink.net','windstream.net','mindspring.com','sbcglobal.net','juno.com','netzero.net','zohomail.com','googlemail.com','gmx.com','charter.net','frontier.com','myyahoo.com','juno.com','tds.net','fastmail.com','brighthouse.com','rr.com','gmail.co','att.com','netscape.net','peoplepc.com','knology.net','mchsi.com','usa.com'}
SHARED=re.compile(r'permit|dot(com|service|comp)|complian|trucking(service|permits)|safety|fmcsa|consult|filing|insur|tagagency|tagand|fleetserv',re.I)
DROP=re.compile(r'(?i)c ?& ?s wholesale|oneblood|mears motor|massey serv|mosaic|sea ?world|boeing|siemens|menzies|borden dairy|breakthru|gulfeagle|miller electric|co-?op\b|cooperative|electric coope|credit union|food bank|feeding north|farm share|l3harris|sherwood barton|img academy|reworld|orion marine|vecellio|consor eng|dex imaging|jci jones|qualus|chelco|reithoffer|circus|kelly tractor|holland pump|intracoastal environmental|trojan battery|club assist|dni logistics|vystar|integrated home care|united states transport|postal carrier|school bus|the kearney|romac building|new vbb|sun state international|kaneca|colonial cartage')
BIG=re.compile(r'\b(COUNTY|CITY OF|TOWN OF|SCHOOL|DISTRICT|STATE OF|UNIVERSITY|COLLEGE|CHURCH|MINISTR|AUTHORITY|DEPARTMENT|SHERIFF|POLICE|FIRE|TRIBE|FEDEX|UPS|LANDSTAR|RYDER|PUBLIX|SYSCO|PENSKE|AMAZON|WALMART|COCA.?COLA|PEPSI|WASTE MANAGEMENT|REPUBLIC SERVICES|FLORIDA POWER|FPL|TECO|DUKE|AT&T|COMCAST|CSX|JB HUNT|SWIFT|GOODWILL|SALVATION|HABITAT|FOUNDATION|LOCKHEED|CINTAS|ARAMARK|USPS|CROWLEY|SUNBELT|UNITED RENTALS|UHAUL|U-HAUL|FERGUSON|BEACON|ABC SUPPLY|SOUTHERN GLAZER|DISNEY|UNIVERSAL CITY|CARNIVAL|ROYAL CARIBBEAN|BOY SCOUTS|YMCA|HOSPITAL|AIRPORT|TRANSIT)\b')
WAITS=(0,) if 'now' in sys.argv else (60,180,300,600,900,0)
def fetch():
    if os.path.exists('dot.json'): return json.load(open('dot.json'))
    cols='dot_number,legal_name,dba_name,phone,email_address,company_officer_1,power_units,total_drivers,bus_units,classdef,phy_street,phy_city,phy_zip,mcs150_date,business_org_desc,crgo_passengers,crgo_household,crgo_construct,crgo_bldgmat,crgo_coldfood,crgo_produce'
    out=[]
    for off in range(0,200000,5000):
        pg=f'dotpage_{off}.json'
        if os.path.exists(pg):
            j=json.load(open(pg)); out+=j
            if len(j)<5000: break
            continue
        for w in WAITS:
            r=requests.get('https://data.transportation.gov/resource/az4n-8mr2.json',params={'$select':cols,'$where':"phy_state='FL' AND status_code='A' AND email_address IS NOT NULL AND phone IS NOT NULL AND mcs150_date > '20240101'",'$order':'dot_number','$limit':5000,'$offset':off},headers={'User-Agent':crawl.UA},timeout=90)
            if r.status_code!=429: break
            w=max(w,int(r.headers.get('Retry-After') or 0)) if w else 0; print('429, waiting',w,flush=True); time.sleep(w)
        
        if r.status_code==429: print('rate limited: using the',len(out),'saved so far',flush=True); return out
        r.raise_for_status()
        j=r.json(); json.dump(j,open(pg,'w')); out+=j; time.sleep(6); print('fetched',len(out),flush=True)
        if len(j)<5000: break
    json.dump(out,open('dot.json','w')); return out
ACR={'LLC','PA','PC','USA','AC','A/C','HVAC','FL','US','II','III','JR','GC','LP','LLP','DBA','CORP.'}
def title(s):
    t=' '.join(w if w in ACR or re.search(r'\d|&',w) and len(w)<5 else w.capitalize() if not re.match(r"[A-Z]'",w) else w.title() for w in s.split())
    return re.sub(r'\bInc\b\.?$','Inc.',re.sub(r'\bLlc\b\.?','LLC',t)).replace(' Of ',' of ').replace(' And ',' and ')
RULES=[(r'\bmov(ing|ers)\b|relocat|van lines','business process automation software','Automated moving quotes, crew scheduling and job tracking.'),
(r'charter|limo|shuttle|motor ?coach|\bcoach|\btours?\b|trolley|\bbus(es)?\b','web application development','Online booking, trip scheduling and payment system.'),
(r'harvest|citrus|\bfarms?\b|nurser|grove|growers|sod\b|\bag\b','workflow management system','Crew, field and delivery tracking system.'),
(r'roof|plumb|air cond|a/c|hvac|electric|landscap|lawn|\btree\b|\bpool|pest|septic|fence|irrigation|clean(ing|ers)|restoration|\bglass\b|painting|sweep|refrigeration serv|cooling','custom mobile app development','Field crew app for scheduling, job photos and invoices.'),
(r'construct|contract|builder|concrete|excavat|grading|paving|asphalt|site ?(work|prep)|demolition|\bcrane|underground|structural|utilit|dredg|engineer|drilling|masonry|gunite|barricad|bridge|guardrail|telecom|infrastructure','workflow management software','Project, equipment and job costing system.'),
(r'manufactur|fabricat|\bmfg|machin(e|ing) shop|weld(ing|ers)|cabinet|truss|precast|\bsigns?\b|iron works|aluminum|industries|sheds','custom ERP development','ERP for production, inventory and delivery.'),
(r'waste|recycl|dumpster|disposal|garbage|\bfuels?\b|\boil\b|petrol|propane|natural gas|environment|sanitation|portable','workflow automation software','Route, pickup and customer billing automation.'),
(r'wholesale|distribut|suppl(y|ies)|\bfoods?\b|produce|beverage|seafood|ice cream|lumber|\btiles?\b|\bstone|materials|export|rentals?\b|equipment|\bparts|furniture|fertilizer|chemical|paper|\btires?\b|hardware|flower|dairy|vending','B2B portal development','Customer ordering portal linked to stock and delivery.'),
(r'truck|transport|\btrans\b|logistic|freight|haul|express|carrier|cargo|\btow|wrecker|deliver|courier|dispatch|intermodal|shipping','T','')]
def need(r,site):
    n=(r['legal_name']+' '+r.get('dba_name','')).lower(); pu=int(float(r['power_units'])); dr=int(float(r.get('total_drivers') or 0)); fact=f' DOT record lists {pu} vehicles and {dr} drivers.'
    if not site: return 'website app developer','New business website with services and quote requests.'+fact+' Uses a free email address, so it may have no website. Confirm on the call.'
    blob=(site.get('title','')+' '+site.get('desc','')).lower()
    for t in(n,blob):
        for p,k,d in RULES:
            if re.search(p,t):
                if k!='T': return k,d+fact
                if pu>=50: return 'enterprise software development','Company-wide dispatch, maintenance and billing platform.'+fact
                if pu>=20: return 'ERP software development services','ERP for dispatch, fleet maintenance and billing.'+fact
                return 'business mobile applications','Driver app for jobs, tracking and proof of delivery.'+fact
    return 'business automation software','System to automate scheduling, fleet and reporting.'+fact
async def sites(cs):
    sem=asyncio.Semaphore(50); out={}
    if os.path.exists('dot_sites.jsonl'):
        for l in open('dot_sites.jsonl',encoding='utf-8'): x=json.loads(l); out[x['id']]=x
    todo=[c for c in cs if c['dom'] not in out]
    async with aiohttp.ClientSession(headers={'User-Agent':crawl.UA},connector=aiohttp.TCPConnector(limit=80),max_field_size=32768,max_line_size=32768) as s:
        with open('dot_sites.jsonl','a',encoding='utf-8') as f:
            for k,fut in enumerate(asyncio.as_completed([asyncio.create_task(crawl.one(s,sem,dict(id=c['dom'],website=c['dom']))) for c in todo]),1):
                x=await fut; out[x['id']]=x; f.write(json.dumps(x,ensure_ascii=False)+'\n'); f.flush()
                if k%200==0: print('sites',k,'of',len(todo),time.strftime('%H:%M'),flush=True)
    return out
def main(limit):
    R=fetch(); c=[]; seen=set(); why=collections.Counter()
    ec=collections.Counter(r['email_address'].lower().split('@')[-1] for r in R); pc=collections.Counter(r['phone'] for r in R)
    for r in R:
        try: pu=int(float(r.get('power_units') or 0)); dr=int(float(r.get('total_drivers') or 0))
        except ValueError: continue
        e=r['email_address'].lower().strip(); p=re.sub(r'\D','',r['phone'])[-10:]
        if not(6<=pu<=600 and 3<=dr<=600): continue
        if BIG.search(r['legal_name']) or DROP.search(r['legal_name']+' '+r.get('dba_name','')) or r.get('classdef','').startswith(('FED','STATE','LOCAL','INDIAN')) or not re.fullmatch(r"[a-z0-9._%+'-]+@[a-z0-9.-]+\.[a-z]{2,}",e) or len(p)!=10 or p[:3] not in build.FLAC|build.TOLL or not re.match('3[234]',r.get('phy_zip','')): why['filtered']+=1; continue
        if pc[r['phone']]>1 or SHARED.search(e): why['shared contact or filing agent']+=1; continue
        dom=e.split('@')[1]; free=dom in FREE
        if not free and ec[dom]>1: why['shared domain']+=1; continue
        c.append(dict(r,dom=dom,free=free,p=p,e=e,pu=pu))
    print('candidates',len(c),'own domain',sum(not x['free'] for x in c),'free email',sum(x['free'] for x in c),why)
    own=sorted((x for x in c if not x['free']),key=lambda x:-x['pu'])[:limit]
    S=asyncio.run(sites(own))
    have=list(csv.reader(open('loaded_in_sheet.tsv',encoding='utf-8'),delimiter='\t'))
    nk=lambda s:re.sub(r'\W|\b(inc|llc|pa|corp|the|co)\b','',s.lower()); names={nk(h[1]) for h in have}; phones={q for h in have for q in re.findall(r'\d{10}',re.sub(r'[() -]','',h[4]))}; doms={crawl.domain(h[5]) for h in have}
    rows=[]
    for r in own+sorted((x for x in c if x['free'] and x['pu']>=10),key=lambda x:-x['pu']):
        s=None if r['free'] else S.get(r['dom'])
        if not r['free']:
            if not s or not s['ok'] or re.search(r'facebook|instagram|linkedin|google\.|\.gov$|\.edu$',s['dom']): continue
            blob=(s.get('title','')+' '+s.get('desc','')+' '+s.get('text','')).lower(); dig=set(s.get('phones',[]))
            core=[w for w in re.findall(r'[a-z0-9]{4,}',(r['legal_name']+' '+r.get('dba_name','')).lower()) if w not in('corp','company','services','service','transport','trucking','florida','group','enterprises','construction','logistics','south')]
            if re.search(r'domain (is )?for sale|parked|coming soon|under construction|just a moment|buy this domain|godaddy',blob): continue
            if not(r['p'] in dig or any(w in blob or w in r['dom'] for w in core)): why['website does not match company']+=1; continue
        if r['free'] and not re.search(r'\b(INC|LLC|CORP|CO|COMPANY|SERVICES?|LLP|LTD)\b',r['legal_name']): continue
        nm=title(r.get('dba_name') or r['legal_name']); nm=title(r['legal_name']) if len(nm)<4 else nm
        if nk(nm) in names or r['p'] in phones or (s and s['dom'] in doms): why['duplicate']+=1; continue
        names.add(nk(nm)); phones.add(r['p'])
        if s: doms.add(s['dom'])
        off=' '.join((r.get('company_officer_1') or '').split()); f=s.get('founder') if s else None
        f=build.fixf(f,nm) if f and not build.BADNAME.search(f[0]) else None
        own_=f'{f[0]} ({f[1]})' if f else f'{title(off)} (Company officer)' if len(off.split())>1 and not re.search(r'\d',off) else 'Not publicly available'
        extra=[x for x in (s or {}).get('emails',{}) if s and x.split('@')[1]==r['dom'] and x!=r['e'] and not build.BADUSER.search(x)][:2]
        loc=f"{title(r['phy_street'])}, {title(r['phy_city'])}, FL {r['phy_zip'][:5]}"
        kw,nd=need(r,s)
        rows.append([kw,nm,own_,', '.join([r['e']]+extra),f"({r['p'][:3]}) {r['p'][3:6]}-{r['p'][6:]}",'https://'+s['final'].split('//')[1].split('/')[0] if s else 'No website listed','https://www.google.com/maps/search/?api=1&query='+quote_plus(f'{nm}, {loc}'),loc,nd])
    w=[x for x in rows if x[5]!='No website listed']; n=[x for x in rows if x[5]=='No website listed'][:100]
    for fn,v in(('dot_leads.tsv',w),('dot_nosite.tsv',n)):
        with open(fn,'w',encoding='utf-8',newline='') as fh: csv.writer(fh,delimiter='\t').writerows(v)
    print('with website',len(w),'no website',len(n),why); print(collections.Counter(x[0] for x in w).most_common())
if __name__=='__main__': main(int(sys.argv[1]) if len(sys.argv)>1 else 700)
