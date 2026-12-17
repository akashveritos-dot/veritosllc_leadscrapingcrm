"""Old 965 + new 668 -> dedupe -> 0-100 score with reasons -> discovery details -> email drafts for 70+.
Writes final_top.tsv (top 600), final_overflow.tsv, final_all.csv, leads_mysql.sql."""
import csv,json,re,os,time,hashlib,collections
import describe,crawl
rd=lambda f:list(csv.reader(open(f,encoding='utf-8'),delimiter='\t'))
ist=lambda f:time.strftime('%Y-%m-%d %H:%M IST',time.localtime(os.path.getmtime(f)))  # PC clock is IST
# rows: (9-col detailed row, original short need)
old=[(d,o[8]) for d,o in zip(rd('detailed.tsv'),rd('loaded_in_sheet.tsv'))]
new=[(d,o[8]) for d,o in zip(rd('new_detailed.tsv'),rd('new_raw.tsv'))]
assert all(d[1]==o[1] for d,o in zip(rd('detailed.tsv'),rd('loaded_in_sheet.tsv')))
# discovery sources
DOT=json.load(open('dot.json')); byphone={}
for i,r in enumerate(DOT): byphone.setdefault(re.sub(r'\D','',r['phone'])[-10:],(i,r))
first_run={json.loads(l)['id'] for l in list(open('dot_sites.jsonl',encoding='utf-8'))[:974]}
OSM={}
for l in open('crawl.jsonl',encoding='utf-8'):
    x=json.loads(l); OSM.setdefault(crawl.domain(x.get('website') or ''),x); OSM.setdefault(x['name'].lower(),x)
T_CRAWL=ist('crawl.jsonl'); T_DOT2=ist('dot_sites.jsonl'); T_DOT1='2026-12-17 21:08 IST'
JUNK=re.compile(r'^(Open Positions|Operator \w+|Christ Community|Nuage Designs|Precision Tank|Pegasus Smooth|Blew Bayou|Sunshine Gasoline)\b')
GIANT=re.compile(r'(?i)hospital|health ?system|university')
FIT={**dict.fromkeys(['log','big','mid','small','move','book'],(25,'logistics and transport, a Veritos industry')),
 'mfg':(25,'manufacturing, a Veritos industry'),**dict.fromkeys(['dist','retail'],(22,'retail and distribution, a Veritos industry')),
 **dict.fromkeys(['med','dental','lab','vet'],(22,'healthcare, a Veritos industry')),**dict.fromkeys(['realty','pm'],(22,'real estate, a Veritos industry')),
 **dict.fromkeys(['fin','ins','acct'],(20,'financial services, a Veritos industry')),
 **dict.fromkeys(['build','field','waste','farm','eng','staff','boat','law'],(16,'good fit for custom software and process automation')),
 'nosite':(14,'needs a website, which Veritos builds'),'biz':(8,'main business not clear')}
SERV={**dict.fromkeys(['log','big','mid','small'],'ERP software and web and mobile apps'),'move':'business process automation and mobile apps','book':'web and mobile booking apps',
 'mfg':'ERP software','dist':'e-commerce platforms and API integrations','retail':'e-commerce platforms',**dict.fromkeys(['med','dental','lab','vet'],'healthcare software'),
 **dict.fromkeys(['realty','pm'],'CRM software and customer portals'),**dict.fromkeys(['law','acct','fin','ins'],'CRM software and business process automation'),
 **dict.fromkeys(['build','eng'],'project management software'),'field':'web and mobile apps','waste':'business process automation','farm':'business process automation',
 'staff':'HR and business software','boat':'custom business software','nosite':'websites and web apps','biz':'custom business software'}
SUBJ={**dict.fromkeys(['log','big','mid','small'],'Dispatch, fleet and billing in one place for {n}'),'move':'Faster moving quotes for {n}','book':'Online booking for {n}',
 'mfg':'Production and stock tracking at {n}','dist':'Online ordering for {n} customers','retail':'Online ordering for {n}',**dict.fromkeys(['med','dental','lab','vet'],'Booking and patient forms at {n}'),
 'realty':'Following up every lead at {n}','pm':'A tenant and owner portal for {n}','law':'A client portal for {n}','acct':'Collecting client documents at {n}','ins':'Tracking renewals at {n}','fin':'Client onboarding at {n}',
 'build':'Job costing and equipment tracking at {n}','eng':'Project tracking at {n}','field':'A crew app for {n}','waste':'Route and billing automation for {n}','farm':'Crew and load tracking for {n}',
 'staff':'Timesheets and placements at {n}','boat':'Parts and service tracking at {n}','nosite':'A website for {n}?','biz':'A quick idea for {n}'}
def cat(s): return 'Very Strong' if s>=85 else 'Strong' if s>=70 else 'Moderate' if s>=50 else 'Weak' if s>=30 else 'Very Weak'
def lc(s): return s[0].lower()+s[1:]
def email(r,g,first,pu,dr,city,kind):
    n=re.sub(r',? (LLC|Inc\.?|Corp\.?|P\.A\.|PLLC|Co\.?)$','',re.sub(r'(\s[-–|:]|\.-|,)\s.*$','',r[1])); h=int(hashlib.md5(r[1].encode()).hexdigest(),16)
    note=dict(x.split(': ',1) for x in r[8].split('\n')); about=note['About']
    hi=f'Hi {first},' if first else f'Hello {n} team,'
    open_=[f'I came across {n} while researching {city} businesses.',f'I was looking at companies in the {city} area and found {n}.',f'I found {n} while researching growing businesses in {city}.'][h%3]
    m=re.search(r'Website mentions ([^.]+)\.',about)
    fact=(f' Your DOT record lists {pu} vehicles and {dr} drivers, so keeping the office and the road in step is probably a daily job.' if pu else '')
    fact+=(f' I saw that your website covers {m[1]}.' if m else '')
    if g=='nosite': fact+=' I could not find a website for the company, so customers searching online may not find you.'
    need=note['May need'].replace('They already have an online tool, so check what is missing. Could offer: ','')
    if 'already have an online tool' in note['May need']: open_+=' I noticed you already offer some online access for customers.'
    cta=['Would a 20-minute call next week be useful?','If it sounds useful, could we set up a short call next week?','Happy to share a few ideas on a short call if that helps.'][h//3%3]
    body=f"""{hi}

{open_}{fact}

One idea that could help: {lc(need)} {note['How it helps']}

At Veritos LLC we build {SERV[g]} for growing companies, shaped around how your team already works.

A quick question: {lc(note['Ask on the call'])} {cta}

Best regards,
[Your Name]
Veritos LLC | +1 302 500 4969 | veritosllc.com
16192 Coastal Highway, Lewes, DE 19958
If this is not relevant, just reply "no" and we will not contact you again."""
    return 'Subject: '+SUBJ[g].format(n=n)+'\n\n'+body
out=[]; seen_n=set(); seen_p=set(); dup=0
for src,rows in(('sheet',old),('new',new)):
    for r,short in rows:
        k=re.sub(r'\W|\b(inc|llc|pa|corp|the|co)\b','',r[1].lower()); ph=set(re.findall(r'\d{10}',re.sub(r'\D','',r[4])))
        if k in seen_n or ph&seen_p: dup+=1; continue
        seen_n.add(k); seen_p|=ph
        g,portal=describe.BASE[short.split('.')[0]]; isdot='DOT record lists' in short or g=='nosite'
        about=r[8].split('\n')[0]; kind=about[7:].split(' in ')[0]; city=r[7].split(',')[-2].strip()
        notes=[]
        if isdot:
            i,d=byphone[re.sub(r'\D','',r[4])[-10:]]; pu=int(float(d['power_units'])); dr=int(float(d.get('total_drivers') or 0))
            first_found=ist(f'dotpage_{i//5000*5000}.json'); osearch='US DOT company register: Florida, active, 6-600 vehicles, filing updated since 2024'
            surl=f"https://safer.fmcsa.dot.gov/query.asp?searchtype=ANY&query_type=queryCarrierSnapshot&query_param=USDOT&query_string={d['dot_number']}"
            last=T_DOT1 if crawl.domain(r[5]) in first_run else T_DOT2
            off=' '.join((d.get('company_officer_1') or '').split())
        else:
            x=OSM.get(crawl.domain(r[5])) or OSM.get(r[1].lower()); pu=dr=0; off=''
            if x:
                t=x.get('tags',{}); tag=next((f'{k}={t[k]}' for k in('office','craft','industrial','healthcare','shop','amenity') if k in t),'')
                first_found=ist(f"osm_{x['group']}.json"); surl='https://www.openstreetmap.org/'+x['id']; osearch=f"OpenStreetMap business search, {x['group']} area ({tag})"
            else: first_found=surl=osearch='Not recorded'
            last=T_CRAWL
        f=r[2]
        if JUNK.search(f) or (f!='Not publicly available' and set(f.split(' (')[0].lower().split())<=set(r[1].lower().split())):
            f=f'{off.title()} (Company officer)' if len(off.split())>1 else 'Not publicly available'
        r=r[:2]+[f]+r[3:]
        named='(' in f; officer='Company officer' in f
        fit,fw=FIT[g]; why=[]
        if GIANT.search(r[1]): fit=0; fw='too large for the target size'; notes.append('Likely over 600 employees: poor fit')
        why.append(f'Fit {fit}/25 ({fw})')
        sz=(0 if GIANT.search(r[1]) else 8 if not pu else 10 if pu<10 else 14 if pu<20 else 18 if pu<50 else 20 if pu<=150 else 16 if pu<=300 else 10)
        why.append(f'Size {sz}/20 ('+(f'{pu} vehicles on DOT record' if pu else 'size not known')+')')
        dm=0 if not named else 10 if officer else 20
        why.append(f'Decision-maker {dm}/20 ('+('none found' if not named else 'officer from DOT filing, role not confirmed' if officer else 'leader named on company website')+')')
        em=[e for e in r[3].split(', ') if '@' in e]; free=any(e.split('@')[1] in describe.build.FREE for e in em[:1])
        ct=(5 if free else 12 if em else 0)+(3 if len(em)>1 else 0)+(5 if r[4] else 0)
        why.append(f'Contact {ct}/20 ('+', '.join(x for x in[('free email' if free else 'company email') if em else 'no email','more emails' if len(em)>1 else '','phone' if r[4] else '']if x)+')')
        ev=(8 if r[5].startswith('http') else 2)+(4 if re.search(r'Website mentions|Site has|since \d',about) else 0)+(3 if kind!='Business' else 0)
        why.append(f'Evidence {ev}/15 ('+', '.join(x for x in['website checked' if r[5].startswith('http') else 'no website','services found' if re.search('Website mentions|Site has',about) else '','business type clear' if kind!='Business' else 'business type unclear']if x)+')')
        s=fit+sz+dm+ct+ev
        if not r[5].startswith('http'): notes.append('No website found')
        if free: notes.append('Free email address (not a company domain)')
        notes.append('Email not tested for delivery' if em else 'No email found')
        if officer: notes.append('Contact person from DOT filing; role not confirmed')
        if not pu: notes.append('Company size not known')
        if kind=='Business': notes.append('Main business not clear: check first')
        first=re.sub(r'^(Dr\.?|Mr\.?|Mrs\.?|Ms\.?)\s+','',f).split()[0].title() if named else ''
        out.append(dict(src=src,score=s,pu=pu,row=r,g=g,why=' · '.join(why),cat=cat(s),first_found=first_found,last=last,osearch=osearch,surl=surl,notes='; '.join(notes),
                        mail=lambda r=r,g=g,first=first,pu=pu,dr=dr,city=city,kind=kind:email(r,g,first,pu,dr,city,kind)))
out.sort(key=lambda x:(-x['score'],-x['pu'],x['src']!='sheet'))
top,rest=out[:600],out[600:]
H=['Keyword','Company Name','Score (0-100)','Lead Strength','Why This Score','Founder / Owner','Business Email','Phone Number','Website','Google Maps URL','Location','What They May Need','First Email Draft (not sent)','First Found (IST)','Last Researched (IST)','Original Search','Source URL','Data Notes']
def line(x,with_mail):
    r=x['row']; return [r[0],r[1],x['score'],x['cat'],x['why'],r[2],r[3],r[4],r[5],r[6],r[7],r[8],x['mail']() if with_mail and x['score']>=70 else '',x['first_found'],x['last'],x['osearch'],x['surl'],x['notes']]
T=sorted((line(x,True) for x in top),key=lambda v:(v[0],-v[2],v[1])); O=sorted((line(x,True) for x in rest),key=lambda v:(-v[2],v[1]))
for fn,v in(('final_top.tsv',T),('final_overflow.tsv',O)):
    csv.writer(open(fn,'w',encoding='utf-8',newline=''),delimiter='\t',quoting=csv.QUOTE_ALL,lineterminator='\r\n').writerows(v)
csv.writer(open('final_all.csv','w',encoding='utf-8-sig',newline='')).writerows([['Tab']+H]+[['Leads']+v for v in T]+[['Overflow']+v for v in O])
q=lambda v:str(v) if isinstance(v,int) else "'"+str(v).replace('\\','\\\\').replace("'","''")+"'"
cols=['tab','keyword','company','score','strength','why_score','founder_owner','email','phone','website','maps_url','location','what_they_may_need','email_draft','first_found_ist','last_researched_ist','original_search','source_url','data_notes']
with open('leads_mysql.sql','w',encoding='utf-8') as fh:
    fh.write('USE crm_veritosllc_leads;\nDROP TABLE IF EXISTS florida_leads;\nCREATE TABLE florida_leads (id INT AUTO_INCREMENT PRIMARY KEY, '+', '.join(c+(' INT' if c=='score' else ' TEXT') for c in cols)+');\n')
    for tab,V in(('Leads',T),('Overflow',O)):
        for v in V: fh.write(f"INSERT INTO florida_leads ({','.join(cols)}) VALUES ({','.join(map(q,[tab]+v))});\n")
c=collections.Counter
print('pool',len(out),'dups removed',dup,'| top',len(T),'overflow',len(O))
print('top',c(v[3] for v in T),'from sheet',sum(x['src']=='sheet' for x in top),'new',sum(x['src']=='new' for x in top),'no website',sum(v[8]=='No website listed' for v in T),'emails',sum(bool(v[12]) for v in T))
print('overflow',c(v[3] for v in O),'cut score',top[-1]['score'],'| all',c(x['cat'] for x in out))
assert len({v[1] for v in T+O})==len(T)+len(O)
