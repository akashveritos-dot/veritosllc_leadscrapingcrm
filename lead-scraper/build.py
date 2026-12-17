"""crawl.jsonl -> leads.tsv: filter, dedupe, match likely need + keyword, sort by keyword."""
import json,re,glob,collections,csv
from urllib.parse import quote_plus
FLAC=set('239 305 321 324 352 386 407 448 561 645 656 689 727 728 754 772 786 813 850 863 904 941 954'.split())
TOLL={'800','833','844','855','866','877','888'}
FREE={'gmail.com','yahoo.com','aol.com','hotmail.com','outlook.com','bellsouth.net','comcast.net','att.net','icloud.com','msn.com','ymail.com','live.com','earthlink.net','verizon.net'}
BADUSER=re.compile(r'^(privacy|press|media|career|job|hr$|humanresource|recruit|dpo|legal|abuse|webmaster|web$|noreply|no-reply|donotreply|records|medicalrecords|recordsretention|billing|accessibility|ada|user|name|your|you|email|example|test|support@sentry|reports|epleading|unsubscribe|compliance|investor|mediainq|corpcomm|aphelp|drive$)',re.I)
GOOD=['info','contact','sales','office','hello','inquir','admin','service','team','frontdesk','reception','appointment','quote','estimat']
DROP_NAME=re.compile(r'\b(lockheed|leon medical|teco |fpl |mediagenix|levantage|libertas academy|nautic studios|intermex|florida blue|cano health|conviva|greatflorida|acceptance insurance|florida medical clinic|solved by tanna|galactic technology|the pearl at|two maids|advanced dermatology|roy horn|maternal-fetal|learning tree|mid florida cancer|kalologie|digital health|allora uptown|advance funds|granny nannies|line-x|floors to go|careersource|actsoft|activedoc|rose radiology|prolink staffing|environics|photography|hub fowler|lashes|foundation|chamber of commerce|church|ministr|association|society|county|city of|department|tribe|charit|pregnancy help|museum|school|university|college|library|union|computer|software|web design|marketing|advertis|IT |tech repair|tech shop|movil|cell ?phone|phone repair|kindred|hca |baptist health|adventhealth|advent health|ascension|orlando health|cleveland clinic|memorial healthcare|jackson|nemours|quest diagnostics|labcorp|davita|fresenius|encompass health|larkin|walgreens|cvs|audacy|keller williams|re/max|sotheby|compass|coldwell|century 21|berkshire|exp realty|h&r block|liberty tax|jackson hewitt|fedex|ups store|public storage|restore hyper|edward jones|merrill|morgan stanley|raymond james|uhaul|u-haul|sherwin|ferguson|planned parenthood|aspen dental|banfield|bluepearl|vca |concentra|va clinic|veterans|fcci|akumin|renal care|my hearing center|hearinglife|restore(?= $)|realty one|revive wellington|sblock|the lab miami|brown & brown|marcus & millichap|cbre|jll|cushman|colliers|lennar|pulte|d\.?r\.? horton|toll brothers|servpro|servicemaster|roto-rooter|terminix|orkin|truly nolen|massey services|rollins|two men and a truck|college hunks|pods |iheart|robert half|adecco|manpower|kelly services|aerotek|primerica|new york life|northwestern mutual|state farm|allstate|farmers insurance|geico|fidelity|charles schwab|ameriprise|morgan & morgan|labor finders|lincare|select physical|fyzical|athletico|hearing ?life|miracle ear|heartland dental|sage dental|coast dental|gentle dental|great expressions|lenscrafters|myeyedr|humana|centerwell|chenmed|sanitas|vitas|regus|wework|halifax health|lee health|baycare|uf health|mayo|flagler health|tgh |tampa general|hospital district|moffitt|chase|bank|credit union)\b',re.I)
DROP_OFF={'advertising_agency','graphic_design','publisher','realtor_association','research_institute','radio','broadcaster','web_design','coworking_space','employment_center'}
DROP_HC={'hospital','blood_donation','hospice'}
def kind(t): return next((t[k] for k in('office','craft','industrial','shop','healthcare','amenity','man_made') if t.get(k) not in(None,'yes','company')),'company')
def cat(r):
    k=kind(r['tags']); n=(r['name']+' '+r.get('title','')+' '+r.get('desc','')).lower(); h=lambda *w:any(re.search(r'\b'+x,n) for x in w)
    if k in('lawyer','notary') : return 'law'
    if k in('accountant','tax_advisor'): return 'acct'
    if k=='insurance': return 'ins'
    if k=='property_management': return 'pm'
    if k=='estate_agent': return 'pm' if h('property management','rentals','vacation rental') else 'realty'
    if k in('financial_advisor','financial','mortgage'): return 'fin'
    if k=='veterinary': return 'vet'
    if k=='dentist' or h('dental','dentist','orthodont'): return 'dental'
    if k=='laboratory': return 'lab'
    if k in('doctor','doctors','clinic','physiotherapist','alternative','rehabilitation','psychotherapist','optometrist','counselling','podiatrist','audiologist','centre','speech_therapist','birthing_centre','dialysis','nurse','home_care','occupational_therapist') or (k=='company' and r['tags'].get('healthcare')): return 'med'
    if k=='wholesale' or h('wholesale','distributor','supplier'): return 'dist'
    if k in('logistics','moving_company','courier','transport','freight_forwarder') or h('logistics','freight','trucking','moving company','movers','transportation','courier'): return 'log'
    if k in('engineer','architect','surveyor') : return 'eng'
    if k=='employment_agency' or h('staffing'): return 'staff'
    if k in('construction_company','construction','builder','building_restoration_service') or h('general contractor','construction','home builder','custom homes'): return 'build'
    if k in('roofer','electrician','plumber','hvac','pest_control','gardener','cleaning','window_construction','painter','carpenter','handyman','glaziery','floorer','tiler','insulation','swimming_pool','landscaper','locksmith','septic_system_service','scaffolder','stand_builder','solar','water_softening_equipment_supplier','door_construction','sun_protection','signmaker') or h('roofing','plumbing','hvac','air conditioning','electric','pest','landscap','cleaning','pool service','septic','impact window'): return 'field'
    if k in('works','factory','industrial','metal_construction','cabinet_maker','joiner','sawmill','boatbuilder','stonemason','printer','printing','machinery','warehouse','brewery','distillery','welder','blacksmith','upholsterer','sailmaker') or h('manufactur','fabricat','machining'): return 'mfg'
    if k=='boat' or h('yacht','marine'): return 'boat'
    if k in('trade','hardware','building_materials','electrical','tiles','flooring','kitchen','lighting','furniture','medical_supply','appliance','fabric','rental','doityourself'): return 'retail'
    if k in('caterer','travel_agent','tour_operator','event_management') or h('charter','catering','events','tours'): return 'book'
    if k in('consulting','security','energy_supplier','company') : return 'biz'
    return None
N={ # category: (keyword, need) / alternate when the site already shows a portal or online tool
'law':('customer portal development','Client portal for case updates and document sharing','ai workflow automation','Automated client intake and document handling'),
'acct':('custom web portal development','Secure client portal for tax documents and e-signatures','business process automation','Automated document collection and deadline reminders'),
'ins':('crm software development','CRM to track quotes, renewals and follow-ups','custom crm development','CRM linked to the existing client login'),
'realty':('custom crm development','CRM to track buyer and seller leads, listings and follow-ups','custom crm development','CRM linked to the existing online portal'),
'pm':('web application development','Tenant and owner portal with rent and maintenance tracking','third-party software integration','Connect the existing portal with accounting and maintenance work orders'),
'fin':('digital transformation services','Digital client onboarding and reporting portal','digital transformation services','Digital onboarding linked to the existing client login'),
'dental':('workflow automation software','Online scheduling with reminders and digital patient forms','third-party software integration','Connect online booking with reminders, forms and billing'),
'med':('business process digitization','Digital patient intake, scheduling and records workflow','third-party software integration','Connect the patient portal or booking with intake and billing'),
'vet':('web app development services','Online booking with pet records and reminders','web app development services','Link online booking to pet records and reminders'),
'lab':('custom API integration','Link test orders, results and provider systems','custom API integration','Link the existing portal to provider systems'),
'log':('business process automation software','Dispatch, shipment tracking and quoting system','business process automation software','Link existing tracking to dispatch, quoting and billing'),
'eng':('workflow management system','Project, proposal and job tracking system','workflow management system','Project tracking linked to the existing client login'),
'staff':('workflow management system','Candidate, placement and timesheet tracking','workflow management system','Link the existing portal to timesheets and payroll'),
'dist':('B2B portal development','Wholesale ordering portal with live stock and pricing','ecommerce website development services','Link the online store to stock, pricing and fulfilment'),
'build':('workflow management software','Project, bid and subcontractor management system','workflow management software','Link the existing portal to bids and job costing'),
'field':('custom mobile app development','Field crew app for estimates, scheduling and invoices','custom mobile app development','Field crew app linked to the existing online tools'),
'mfg':('custom ERP development','ERP for production, inventory and job costing','custom ERP development','ERP linked to online orders and inventory'),
'boat':('custom erp','Inventory, service and parts management system','custom erp','Link online sales to inventory, service and parts'),
'retail':('e-commerce website development','Online catalog and ordering linked to stock','custom API integration services','Link the online store to stock, accounting and delivery'),
'book':('web application development','Online booking, quoting and payment system','web application development','Link online booking to scheduling and payments'),
'biz':('business automation software','System to automate quotes, scheduling and reporting','business automation software','Link the existing online tools to internal workflows')}
PORTAL={'customer portal','client portal','patient portal','client login','customer login','patient login','tenant portal','owner portal','add to cart','shop now','book online'}
MANUAL={'fax','print and fill','print & fill','download and complete','download & complete','new patient forms','free estimate','request a quote','get a quote','request an appointment','request appointment','schedule an appointment','maintenance request','rental application','service request'}
BADNAME=re.compile(r'\b(Request|Appointment|Implant|Dentistry|Locksmith|Tampa|Orlando|Schedule|Emergency|Patient|Client|Free|Estimate|Insurance|Mortgage|Property|Management|Law|Firm|Attorney|Lawyer|Roof|Repair|Estate|Agent|Broker|Family|Hospital|Center|Medical|Health|Plumbing|Electric|Heating|Cooling|Landscape|Local|Small|Business|Job|Function|Every|Month|Cryo|Systems|Line|Engineer|Online|Service|Company|Legal|Realty|Homes|Quality|Customer|Roofing|Dental|Over|More|With|Years|Industry|Solutions|Care|Air|Pool|Design|Build|Marine|Yacht|Clinic|Surgery|Vet|Animal|Certified|Trust|Capital|Wealth|Beach|Coast|Gulf|Bay|Island|Key|Naples|Sarasota|Jacksonville|Pensacola|Tallahassee|Gainesville|Ocala|Lakeland|Clearwater|Brandon|Boca|Raton|Delray|Jupiter|Stuart|Welcome|Founding|Emeritus|Elect|Immediate|Testimonials|Reviews|Google|Facebook|Master|Electrician|Doctorate|Bachelor|Science|Honor|Happy|Great|Excellent|Highly|Recommend)\b')
NOF={'Canal Park Office'}  # hand-checked: the name found belongs to another company
def nm0(s): return ' '.join(s.split())
def fixf(f,company):
    """Drop testimonial names; restore a first name cut off before the match."""
    if not f or company in NOF: return None
    c=f[2]; i=c.find(f[0]); pre=c[:i]
    if re.search(r'[!.]?["\u201d]\s*\|?\s*$|recommend|appreciate|thank you|great job|testimonial[^|]*\|[^|]*$|review',pre[-70:],re.I): return None
    m=re.search(r'(?:^|\|\s|\s)((?:[A-Z][a-z]+\s){1,2})$',pre)
    n=f[0]
    if m and not re.search(r'\b(Meet|About|Owner|Mr|Ms|Mrs|Dr|By|Founder|President|The|Our|Attorney|And)\b',m.group(1)): n=(m.group(1)+n).strip()
    if len(n.split())<2 or re.match(r'(Di|De|Van|Von|La|Del)\s',n): return None
    return [n]+list(f[1:])
MAXTOTAL=420
PRI=['mfg','dist','log','build','field','boat','eng','staff','pm','retail','book','vet','biz','fin','ins','acct','realty','lab','dental','med']
NOOFF=DROP_OFF|{'government','political_party','diplomatic','religion','association','ngo','foundation','charity','union','educational_institution','it','telecommunication','politician','administrative','newspaper','university','water_utility','military','vacant'}
def main():
    R=[json.loads(l) for l in open('crawl.jsonl',encoding='utf-8')]
    z=collections.defaultdict(collections.Counter)
    for fn in glob.glob('osm_*.json'):
        for x in json.load(open(fn)):
            t=x['tags']
            if t.get('addr:city') and t.get('addr:postcode'): z[t['addr:postcode'][:5]][t['addr:city']]+=1
    allph={p for r in R for p in r.get('phones') or []}|{re.sub(r'\D','',r['tags'].get('phone') or '')[-10:] for r in R}; alln={re.sub(r'\W|\b(inc|llc|pa|corp|the)\b','',r['name'].lower()) for r in R}
    rows=[];why=collections.Counter();S=[set(),set(),set(),set()]
    R.sort(key=lambda r:(-bool(r.get('founder')),-len(r.get('emails',{}))))
    for r in R:
        t=r['tags']
        def no(w): why[w]+=1
        if not r['ok']: no('site not reachable');continue
        if DROP_NAME.search(r['name']+' ') or t.get('office') in DROP_OFF or t.get('healthcare') in DROP_HC or t.get('craft')in('electronics_repair','photographer') or r['dom'].endswith('.org') or re.search(r'domain (is )?for sale|parked|under construction|coming soon|just a moment|casino|slot',(r.get('title','')+r.get('text','')[:300]).lower()): no('not a fit');continue
        c=cat(r)
        if not c: no('no category');continue
        pc=(t.get('addr:postcode')or'')[:5]
        if not(t.get('addr:state','').upper() in('FL','FLORIDA') or re.match('3[234]',pc) or r['flzip'] or (r['lat'] and r['lat']<30.3 and r['lon']>-87.4)): no('not FL');continue
        core=re.sub(r'\W','',r['dom'].split('.')[0])
        r['emails']=list(dict.fromkeys(re.sub(r'^(20|u003e|3e)(?=[a-z])','',e) for e in r['emails']))
        es=[e for e in r['emails'] if not BADUSER.search(e) and not re.search(r'\.(png|jpg|gif|webp)|example|domain\.|sentry|wix|godaddy',e)]
        own=[e for e in es if e.split('@')[1].endswith(r['dom']) or e.split('@')[1] in FREE or len(core)>5 and re.sub(r'\W','',e.split('@')[1])[:6]==core[:6]]
        own.sort(key=lambda e:(e.split('@')[1] in FREE,next((i for i,g in enumerate(GOOD) if e.startswith(g)),50)))
        own=[e for e in own if 'rememberingvets' not in e]; email=own[0] if own else ''
        osm=re.sub(r'\D','',(t.get('phone')or t.get('contact:phone')or'').split(';')[0])[-10:]
        ph=r['phones']; phone=osm if osm in ph and osm else next((p for p in ph if p[:3] in FLAC),None) or next((p for p in ph if p[:3] in TOLL),None) or (osm if osm[:3] in FLAC|TOLL else '')
        f=r.get('founder'); f=f if f and not BADNAME.search(f[0]) else None; f=fixf(f,nm0(r['name']))
        if not phone: no('no phone');continue
        weak=not email and not f  # phone-only: working site and the phone is printed on it
        if weak and (phone not in ph or c not in PRI): no('no email or owner');continue
        zips=[pc] if pc else list(dict.fromkeys(r['flzip']))
        city=t.get('addr:city') or (z[zips[0]].most_common(1)[0][0] if len(zips)==1 and z.get(zips[0]) else '')
        if not city: no('no location');continue
        city=re.sub(r',?\s*(FL|Florida)$','',city).strip()
        if city.isdigit(): city=z[city].most_common(2)[-1][0] if z.get(city) else ''
        if not city or city.isdigit(): no('no location');continue
        city={'Maimi':'Miami','Ft Lauderdale':'Fort Lauderdale','Ft. Lauderdale':'Fort Lauderdale'}.get(city,city.title() if city.islower() or city.isupper() else city)
        st=' '.join(x for x in(t.get('addr:housenumber'),t.get('addr:street')) if x) if t.get('addr:housenumber') else ''
        if st and t.get('addr:unit'): st+=', '+(t['addr:unit'] if re.match(r'(?i)suite|ste|unit|#|apt|bldg',t['addr:unit']) else 'Unit '+t['addr:unit'])
        loc=', '.join(x for x in(st,city,('FL '+(zips[0] if len(zips)==1 else '')).strip()) if x)
        nm=' '.join(r['name'].split()); nk=re.sub(r'\W|\b(inc|llc|pa|corp|the)\b','',nm.lower())
        keys=(nk,r['dom'],phone,email)
        if any(k and k in s for k,s in zip(keys,S)): no('duplicate');continue
        for k,s in zip(keys,S): s.add(k)
        sg=set(r['signals']); a=N[c]; port=sg&PORTAL or c in('retail','dist') and {'Shopify','WooCommerce'}&set(r['tech'])
        kw,need=(a[2],a[3]) if port else (a[0],a[1])
        ev=[s for s in sorted(sg&PORTAL)+sorted((sg&MANUAL)-{'fax'}) ][:2]
        tech=[x for x in r['tech'] if x not in('Salesforce','Zoho')][:1]
        need+='.'+(' Website mentions '+' and '.join('"%s"'%e for e in ev)+'.' if ev else '')+(f' Site code shows {tech[0]}.' if tech else '')
        rows.append([kw,nm,f'{f[0]} ({f[1].split("/")[0] if "Mortgage" in f[1] else f[1]})' if f else 'Not publicly available',', '.join(own[:3]) or 'Not publicly available',' / '.join(f'({p[:3]}) {p[3:6]}-{p[6:]}' for p in [phone]+([] if 'fax' in r['signals'] else [p for p in ph if p!=phone and p[:3] in FLAC|TOLL][:1])),'https://'+r['final'].split('//')[1].split('/')[0],
          'https://www.google.com/maps/search/?api=1&query='+quote_plus(f'{nm}, {loc}'),loc,need,c,r.get('desc','')[:80],f[2] if f else '',weak])
    strong=[x for x in rows if not x[12]]; wk=sorted((x for x in rows if x[12]),key=lambda x:PRI.index(x[9]))
    print('strong',len(strong),'phone-only available',len(wk)); rows=strong+wk[:max(0,MAXTOTAL-len(strong))]
    for fn in sorted(glob.glob('nw_*.json')):  # phone listed, no website listed
        for x in json.load(open(fn)):
            t=x['tags']; nm=' '.join(t['name'].split()); city=t.get('addr:city',''); c0=x.get('center',x)
            p=re.sub(r'\D','',re.split('[;,/]',t.get('phone') or t.get('contact:phone') or '')[0])[-10:]
            if any(k.startswith('brand') for k in t) or t.get('operator:type') in('government','public') or t.get('office') in NOOFF or t.get('healthcare') in DROP_HC or DROP_NAME.search(nm+' ') or len(p)!=10 or p[:3] not in FLAC|TOLL or len(nm)<4: why['nw: not a fit']+=1; continue
            z5=(t.get('addr:postcode') or '')[:5]
            if not city and z.get(z5): city=z[z5].most_common(1)[0][0]
            if not city or (z5 and not re.match('3[234]',z5)) or not(z5 or t.get('addr:state')=='FL' or c0['lat']<30.3): why['nw: no location']+=1; continue
            nk=re.sub(r'\W|\b(inc|llc|pa|corp|the)\b','',nm.lower())
            if nk in S[0] or p in S[2] or p in allph or nk in alln: why['nw: duplicate or has website']+=1; continue
            S[0].add(nk); S[2].add(p)
            st=' '.join(v for v in(t.get('addr:housenumber'),t.get('addr:street')) if v) if t.get('addr:housenumber') else ''
            loc=', '.join(v for v in(st,re.sub(r',?\s*(FL|Florida)$','',city).strip(),('FL '+z5).strip()) if v)
            e=(t.get('email') or t.get('contact:email') or '').lower()
            shop=t.get('shop') and t.get('shop') not in('car_repair','beauty')
            kw='e-commerce website development' if shop else 'website app developer'
            need='New website with '+('online catalog and ordering' if shop else 'online booking and contact forms' if t.get('healthcare') or t.get('amenity') or t.get('shop') else 'service pages and quote requests')+'. No website on its public listing; confirm on the call.'
            rows.append([kw,nm,'Not publicly available',e or 'Not publicly available',f'({p[:3]}) {p[3:6]}-{p[6:]}','No website listed','https://www.google.com/maps/search/?api=1&query='+quote_plus(f'{nm}, {loc}'),loc,need,'nw',kind(t),''])
    rows.sort(key=lambda x:(x[0].lower(),x[1].lower()))
    json.dump(rows,open('rows.json','w',encoding='utf-8'),ensure_ascii=False)
    with open('leads.tsv','w',encoding='utf-8',newline='') as fh: csv.writer(fh,delimiter='\t').writerows([x[:9] for x in rows])
    for i,s in enumerate(S): assert i or len(s)>=len(rows)
    print('rows',len(rows),'email',sum('@' in x[3] for x in rows),'founder',sum('(' in x[2] for x in rows)); print(why.most_common()); print(collections.Counter(x[0] for x in rows).most_common())
    return rows
if __name__=='__main__':
    assert fixf(['Serrano Bauza','Founder','Commerce | Gustavo Serrano Bauza | Founder'],'x')[0]=='Gustavo Serrano Bauza'
    assert fixf(['Jude Phillips','CEO','Well done!" | Jude Phillips | CEO'],'x') is None
    main()
