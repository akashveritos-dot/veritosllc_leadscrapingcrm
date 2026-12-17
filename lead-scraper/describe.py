"""Turns the short need into a sales-ready note using facts found on the company's site / DOT record.
usage: python describe.py in.tsv out.tsv   (9-column lead rows)"""
import json,re,csv,sys,os,collections
import build,crawl
TYPE=[(p,l) for p,l in (x.split('=>') for x in r'''roof=>Roofing contractor
plumb=>Plumbing company
septic=>Septic service company
\bhvac\b|air cond|a/c\b|\bac repair|heating (and|&) (air|cooling)=>Air conditioning (HVAC) company
pest|termite=>Pest control company
landscap|lawn|\bsod\b|irrigation=>Landscaping company
tree service|\btree\b=>Tree service company
\bpools?\b=>Pool company
fenc(e|ing)\b=>Fence company
garage door=>Garage door company
impact window|windows? (and|&) doors?|\bglass\b|window screen=>Window and glass company
pav(ing|ement|ers)|asphalt=>Paving company
gunite=>Pool and gunite contractor
concrete|ready ?mix=>Concrete company
excavat|site ?(work|prep)|grading|land clearing=>Site work and excavation contractor
drilling|dewatering|boring=>Drilling contractor
demolition=>Demolition contractor
\bcranes?\b=>Crane service company
barricad|traffic control|guardrail=>Road safety and traffic control company
underground|utility contract|utilities=>Utility contractor
electric(al|ian)?\b=>Electrical contractor
survey(ing|or)=>Land surveying company
property management|apartments=>Property management company
veterinar|animal (hospital|clinic)|pet clinic=>Veterinary clinic
orthodont=>Orthodontic practice
dentist|dental=>Dental practice
chiropract=>Chiropractic clinic
dermatolog=>Dermatology clinic
plastic surg|cosmetic surg=>Cosmetic surgery practice
physical therap|rehab=>Therapy and rehabilitation clinic
optometr|eye ?care|\beye\b|vision care=>Eye care clinic
counsel|mental health|psychiatr|psycholog=>Counseling and mental health practice
imaging|radiolog|\bmri\b|ultrasound=>Medical imaging center
hearing=>Hearing care clinic
immigration=>Immigration law firm
injury|accident lawyer=>Personal injury law firm
divorce|family law=>Family law firm
law (firm|office|group)|attorney|lawyer|legal=>Law firm
notary|apostille=>Notary service
bookkeep|accounting|accountant|\bcpa\b|\btax(es)?\b=>Accounting and tax firm
insurance=>Insurance agency
mortgage=>Mortgage company
title (company|insurance|agency)=>Title company
wealth|financial (advis|plan)=>Financial advisory firm
realty|real estate|realtor|brokerage|homes for sale=>Real estate company
yacht=>Yacht company
boat|marine|outboard=>Boat and marine company
mov(ing|ers)\b|relocat=>Moving company
limo(usine)?\b=>Limousine service
charter|motor ?coach|\bbus(es)?\b|shuttle|\btours?\b|trolley=>Passenger transport and tour company
\btow(ing)?\b|wrecker=>Towing company
harvest|citrus|\bfarms?\b|growers=>Farming and harvesting company
nursery|nurseries=>Plant nursery
dumpster|waste|garbage|recycl|disposal=>Waste and recycling company
propane|\bfuels?\b|petrol|\boil (co|company|inc)=>Fuel supplier
seafood=>Seafood distributor
produce\b=>Produce distributor
ice cream|dairy=>Frozen food and dairy distributor
beverage|\bbeer\b(?!.*brew)=>Beverage distributor
brew(ery|ing)|distillery=>Brewery or distillery
cater(ing|er)=>Catering company
\btires?\b=>Tire company
furniture=>Furniture company
floor(ing|s)\b=>Flooring company
cabinet|countertop|marble|granite|kitchen=>Kitchen, cabinet and stone company
lumber|building (supply|supplies|materials)=>Building materials supplier
wholesale|distribut=>Wholesale distributor
fertilizer|chemical=>Chemical and fertilizer supplier
manufactur|fabricat|iron works|truss|precast|weld=>Manufacturing and fabrication company
\bsigns?\b=>Sign company
telecom|cable|fiber=>Telecom contractor
restoration|water damage|mold=>Property restoration company
clean(ing|ers)|janitor=>Cleaning company
general contractor|construction|builder|remodel=>Construction company
engineer=>Engineering company
staffing|recruit=>Staffing company
security=>Security company
equipment|rentals?\b=>Equipment company
freight|truck|transport|logistic|haul|carrier|cargo|express|courier|deliver=>Trucking and logistics company
suppl(y|ies)\b=>Supply company'''.split('\n'))]
SERV=[x.strip() for x in '''roof repair,roof replacement,metal roofing,gutters,water heaters,drain cleaning,duct cleaning,ac repair,ac installation,maintenance plans,lawn care,irrigation,tree removal,landscape design,hardscape,pool construction,pool service,screen enclosures,impact windows,hurricane shutters,generators,panel upgrades,mold remediation,water damage,fire damage,pressure washing,carpet cleaning,site development,land clearing,excavation,demolition,concrete pumping,paving,sealcoating,striping,directional drilling,dredging,design-build,remodeling,new construction,commercial construction,flatbed,refrigerated,dry van,heavy haul,intermodal,container drayage,warehousing,freight brokerage,last mile,auto transport,ltl,dump trucks,local moving,long distance moving,airport transfers,school trips,charter buses,corporate events,towing,roadside assistance,dumpster rental,recycling,portable toilets,septic pumping,fuel delivery,propane delivery,lubricants,crane rental,equipment rental,custom cabinets,countertops,flooring,mattresses,wholesale,food service,seafood,frozen foods,custom fabrication,welding,machining,precast,surveying,permitting,inspections,environmental services,personal injury,car accident,family law,divorce,estate planning,probate,bankruptcy,immigration,criminal defense,business law,real estate law,tax preparation,bookkeeping,payroll,tax resolution,auto insurance,home insurance,health insurance,commercial insurance,life insurance,medicare,property management,vacation rentals,home buying,retirement planning,investment management,mortgage loans,dental implants,invisalign,teeth whitening,cosmetic dentistry,pediatric,primary care,urgent care,weight loss,hormone therapy,botox,physical therapy,chiropractic,pain management,telehealth,iv therapy,mri,ultrasound,hearing aids,eye exams,contact lenses,vaccinations,grooming,wellness exams,counseling,catering,yacht sales,boat repair,security guards,staffing'''.split(',')]
CAP={'ac repair':'AC repair','ac installation':'AC installation','ltl':'LTL freight','mri':'MRI','iv therapy':'IV therapy','invisalign':'Invisalign','botox':'Botox','medicare':'Medicare','auto transport':'auto transport'}
# group: (what they may need, how it helps, question to ask)
T={
'law':('A private client portal where clients can see their case status, upload papers and message the office.','Fewer "what is happening with my case?" calls, and no lost documents.','How do clients send you documents and check on their case today?'),
'acct':('A secure client portal to collect tax papers, get signatures and send automatic reminders.','Less chasing clients by phone and email, especially in tax season.','How do you collect documents from clients during tax season?'),
'ins':('A customer system (CRM) that tracks every quote, policy renewal and follow-up in one place.','No missed renewals, and agents know who to call each day.','How do you keep track of quotes and renewal dates today?'),
'realty':('A customer system (CRM) that keeps buyers, sellers, listings and follow-ups together.','Agents reply faster and fewer leads are forgotten.','Where do your new leads go, and who follows up with them?'),
'pm':('An online portal for tenants and owners, with rent payments, repair requests and reports.','Fewer phone calls, faster repairs and clearer reports for owners.','How do tenants report repairs and pay rent today?'),
'fin':('An online sign-up and client area for forms, documents and account updates.','New clients start faster with less paperwork.','How many steps does it take to sign up a new client?'),
'dental':('Online booking with automatic reminders, digital patient forms and billing in one flow.','Fewer missed appointments and less typing at the front desk.','How do you handle reminders and new patient forms today?'),
'med':('Digital patient forms, online booking and reminders linked to the records and billing system.','Less paperwork for staff and shorter waiting time for patients.','Which patient tasks still use paper or phone calls?'),
'vet':('Online booking with pet records, vaccine reminders and a simple app for pet owners.','More repeat visits and fewer phone calls for the front desk.','How do you remind pet owners about visits and vaccines?'),
'lab':('A system that links test orders, reports and billing with the doctors who send patients.','Faster reports and fewer manual errors.','How do doctors send you orders and receive reports?'),
'eng':('A project system for proposals, deadlines, drawings and staff hours.','Managers can see which jobs are late or over budget.','How do you track project deadlines and hours today?'),
'staff':('A system to track candidates, placements, timesheets and billing.','Faster hiring and fewer timesheet mistakes.','How do you collect timesheets and match people to jobs?'),
'boat':('One system for boat and parts stock, service jobs and customer history.','Staff can find parts and job status quickly.','How do you track parts and service jobs today?'),
'retail':('An online store or catalog linked to stock, orders and accounting.','Customers can order any time, and stock numbers stay correct.','Can customers see your stock and order online today?'),
'book':('Online booking with live availability, quotes and payment.','More bookings without back-and-forth calls and emails.','How does a customer book and pay today?'),
'biz':('One simple system for quotes, scheduling, customers and reports.','Less work in Excel and paper, and the owner sees everything in one place.','Which daily task takes your team the most time?'),
'dist':('An online ordering site for business customers, with live stock, prices and delivery status.','Fewer phone orders and fewer mistakes.','How do your customers place orders today: phone, email or online?'),
'build':('A project system for bids, job costs, equipment, crews and subcontractors.','The team can see the real cost of each job before money is lost.','How do you track job costs and equipment across your sites?'),
'field':('A mobile app for crews with the daily schedule, job photos, estimates and invoices.','The office knows where each job stands, and invoices go out faster.','How do crews get their daily jobs and send back photos or invoices?'),
'mfg':('A business system (ERP) that joins production, stock, purchasing and delivery.','Less wasted material and better delivery dates.','How do you track stock and production today?'),
'move':('Automatic moving quotes, crew scheduling and live job tracking.','Faster quotes win more jobs, and crews are used better.','How long does it take to send a quote to a customer?'),
'farm':('A system to track crews, fields, loads and deliveries.','Clear daily numbers for labor, loads and payments.','How do you record crew hours and loads each day?'),
'waste':('Route planning, pickup tracking and automatic customer billing.','Less fuel, fewer missed stops and faster payment.','How do you plan routes and bill customers today?'),
'big':('One company-wide platform for dispatch, vehicle maintenance, driver records and billing.','Large fleets lose time when these are in separate tools.','How many different systems does your team use for dispatch, maintenance and billing?'),
'mid':('A business system (ERP) that joins dispatch, vehicle maintenance and billing.','Fewer breakdowns, faster invoices and one clear view of the fleet.','How do you plan loads and track vehicle maintenance today?'),
'small':('A driver app for daily jobs, live tracking and photo proof of delivery.','The office stops calling drivers for updates, and customers are paid for faster.','How do drivers send you delivery papers today?'),
'nosite':('A professional website that shows services, service area and a quote request form.','Customers and partners can find them on Google and trust the business.','Do you have a website now? How do new customers find you?')}
T['small']=(T['small'][0],'The office stops calling drivers for updates, and invoices go out faster.',T['small'][2])
T['log']=('A system for dispatch, shipment tracking, quotes and billing.','Customers can track their shipment, and staff spend less time on calls.','How do customers check where their shipment is?')
BASE={}
for c,v in build.N.items(): BASE[v[1]]=(c,False); BASE[v[3]]=(c,v[1]!=v[3])
BASE|={'Automated moving quotes, crew scheduling and job tracking':('move',0),'Online booking, trip scheduling and payment system':('book',0),'Crew, field and delivery tracking system':('farm',0),'Field crew app for scheduling, job photos and invoices':('field',0),'Project, equipment and job costing system':('build',0),'ERP for production, inventory and delivery':('mfg',0),'Route, pickup and customer billing automation':('waste',0),'Customer ordering portal linked to stock and delivery':('dist',0),'Company-wide dispatch, maintenance and billing platform':('big',0),'ERP for dispatch, fleet maintenance and billing':('mid',0),'Driver app for jobs, tracking and proof of delivery':('small',0),'System to automate scheduling, fleet and reporting':('biz',0),'New business website with services and quote requests':('nosite',0)}
DEF=dict(law='Law firm',acct='Accounting and tax firm',ins='Insurance agency',realty='Real estate company',pm='Property management company',fin='Financial services company',dental='Dental practice',med='Healthcare provider',vet='Veterinary clinic',lab='Medical testing or imaging center',log='Trucking and logistics company',eng='Engineering company',staff='Staffing company',dist='Distribution and supply company',build='Construction company',field='Field service contractor',mfg='Manufacturing company',boat='Boat and marine company',retail='Retail and supply company',book='Booking and travel service company',move='Moving company',farm='Farming and harvesting company',waste='Waste, fuel or environmental company',big='Trucking and logistics company',mid='Trucking and logistics company',small='Trucking and logistics company',biz='Local business',nosite='Local business with vehicles')
SITES={}
for fn in('crawl.jsonl','dot_sites.jsonl'):
    if os.path.exists(fn):
        for l in open(fn,encoding='utf-8'):
            x=json.loads(l)
            if x.get('ok'): SITES[x['dom']]=x
# only let a site change the type inside related groups, so one stray word cannot relabel a law firm as a roofer
OK={'law':'law|legal|notary','acct':'account','ins':'insur','realty':'real estate|title|mortgage','pm':'property|real estate','fin':'financ|mortgage','dental':'dental|ortho|counsel','med':'clinic|practice|center|care','vet':'veter','lab':'imaging'}
MAN=json.load(open('types_manual.json',encoding='utf-8'))
def kind(g,name,s):
    if name in MAN: return MAN[name]
    for t in (name.lower(),(s or {}).get('title','').lower()):
        for p,l in TYPE:
            if re.search(p,t) and (g not in OK or re.search(OK[g],l.lower())): return l
    return DEF[g] if g not in('biz','nosite') else 'Business'
def note(r):
    if r[8].startswith('About:'): return r[8]
    g,portal=BASE[r[8].split('.')[0]]; s=SITES.get(crawl.domain(r[5])) if r[5].startswith('http') else None
    city=r[7].split(',')[-2].strip(); need,how,ask=T[g]
    blob=' '.join((s or {}).get(k) or '' for k in('title','desc','text')).lower()
    a=[f'{kind(g,r[1],s)} in {city}, Florida.']
    if a[0].startswith('Business in'): a.append('Their main service is not clear from public information, so check before calling.')
    sv=[CAP.get(x,x) for x in SERV if re.search(r'\b'+re.escape(x)+r'\b',blob)][:4]
    if sv: a.append('Website mentions '+(', '.join(sv[:-1])+' and '+sv[-1] if len(sv)>1 else sv[0])+'.')
    y=re.search(r'(?:since|established(?: in)?|founded in|est\.?)\s+((?:19[2-9]|20[012])\d)\b',blob)
    if y and int(y[1])<=2026: a.append(f'Website says since {y[1]}.')
    f=re.search(r'DOT record lists (\d+) vehicles and (\d+) drivers',r[8])
    if f: a.append(f'Its DOT record lists {f[1]} vehicles and {f[2]} drivers.')
    if g=='nosite': a.append('Uses a free email address, so it may have no website.')
    q=re.findall(r'"([^"]+)"',r[8]); t=re.search(r'Site code shows ([^.]+)\.',r[8])
    q=[x for i,x in enumerate(q) if not any(set(x.split())<=set(y.split()) and x!=y for y in q)]
    if q: a.append('Site has '+' and '.join(f'"{x}"' for x in q)+'.')
    if t: a.append(f'Website uses {t[1]}.')
    if portal: need='They already have an online tool, so check what is missing. Could offer: '+need[0].lower()+need[1:]
    return '\n'.join(['About: '+' '.join(a),'May need: '+need,'How it helps: '+how,'Ask on the call: '+ask])
if __name__=='__main__':
    R=list(csv.reader(open(sys.argv[1],encoding='utf-8'),delimiter='\t'))
    for r in R: r[8]=note(r)
    assert all(r[8].count('\n')==3 for r in R)
    csv.writer(open(sys.argv[2],'w',encoding='utf-8',newline=''),delimiter='\t').writerows(R)
    print(len(R),'avg words',sum(len(r[8].split()) for r in R)//len(R),collections.Counter(r[8][7:].split(' in ')[0] for r in R).most_common(75))
