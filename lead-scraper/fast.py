"""Per tile: businesses with phone and/or website. nw_<tile>.json = phone but no website; osm_<tile>.json = website."""
import re,json,os,time,requests
src=open('discover.py',encoding='utf-8').read(); ns={}
exec(src[src.index('S='):src.index('F=[')],ns); exec(src[src.index('T={'):src.index('left=')],ns); T=ns['T']
T={'miami_a':(25.65,-80.45,25.85,-80.1),'miami_b':(25.85,-80.45,25.98,-80.1),'miami_c':(25.4,-80.55,25.65,-80.2),'brow_a':(25.98,-80.45,26.15,-80.05),'brow_b':(26.15,-80.35,26.33,-80.05),'pb_a':(26.33,-80.3,26.6,-80.0),'pb_b':(26.6,-80.35,27.0,-80.0),'sara':(27.0,-82.75,27.6,-82.1),'dayt':(28.95,-81.4,29.6,-80.8)}|T
def q(t):
    b='[out:json][timeout:20][maxsize:67108864][bbox:%s,%s,%s,%s];('%T[t]
    for k in ['phone']+([] if os.path.exists(f'osm_{t}.json') or '_' in t and t[-2:] in('_a','_b','_c') or t in('sara','dayt') else ['website']):
        b+=f'nwr[~"^(office|craft|industrial|healthcare)$"~"."][name][{k}];nwr[shop~"^(wholesale|trade|boat|hardware|building_materials|electrical|furniture|medical_supply|flooring|tiles|kitchen|printing|swimming_pool|hvac|rental|industrial|machinery|lighting|fabric|appliance|car_repair|bakery|florist|beauty|jewelry|clothes)$"][name][{k}];nwr[amenity~"^(clinic|doctors|dentist|veterinary|car_wash|childcare)$"][name][{k}];'
    return b+');out center tags;'
left=list(T)
left=[t for t in left if not os.path.exists(f'nw_{t}.json')]
for a in range(1):
    for t in left[:]:
        st=''
        try:
            r=requests.post('https://overpass-api.de/api/interpreter',data={'data':q(t)},headers={'User-Agent':'business-research-script/1.0'},timeout=30); st=r.status_code
            if r.ok and 'remark' not in r.json():
                e=r.json()['elements']; W=lambda x:x['tags'].get('website') or x['tags'].get('contact:website') or x['tags'].get('url') or x['tags'].get('brand:website') or x['tags'].get('contact:facebook')
                json.dump([x for x in e if not W(x)],open(f'nw_{t}.json','w'))
                if 'nwr' in q(t) and '[website]' in q(t): json.dump([x for x in e if x['tags'].get('website') or x['tags'].get('contact:website')],open(f'osm_{t}.json','w'))
                left.remove(t); print(t,len(e),'no-site',sum(not W(x) for x in e),flush=True); time.sleep(1.5); continue
        except Exception as ex: st=type(ex).__name__
        print(t,st,end=' ',flush=True); time.sleep(60 if st==429 else 20)
    if not left: break
