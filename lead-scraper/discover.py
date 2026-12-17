"""Florida businesses with a website, from OpenStreetMap (ODbL) via Overpass, tiled -> osm_<tile>.json (resumable)"""
import requests, json, time, os
S='^(wholesale|trade|boat|hardware|building_materials|electrical|furniture|medical_supply|flooring|tiles|kitchen|printing|swimming_pool|hvac|rental|industrial|machinery|lighting|fabric|appliance)$'
F=['office','craft','industrial','"man_made"="works"',f'shop~"{S}"','healthcare','amenity~"^(clinic|doctors|dentist|veterinary)$"']
# small city tiles with low declared timeout/maxsize: far more likely to be admitted by a busy server
T={'tampa':(27.85,-82.6,28.12,-82.3),'stpete':(27.65,-82.82,27.9,-82.6),'clearwater':(27.9,-82.85,28.12,-82.6),'pasco':(28.12,-82.8,28.5,-82.1),'lakeland':(27.8,-82.1,28.2,-81.6),'brandon':(27.65,-82.45,27.95,-82.1),
'orlando':(28.4,-81.5,28.65,-81.2),'orlando_n':(28.65,-81.6,28.95,-81.15),'kissimmee':(28.1,-81.65,28.4,-81.15),'wintergarden':(28.4,-81.85,28.7,-81.5),
'jax':(30.15,-81.8,30.45,-81.55),'jax_e':(30.1,-81.55,30.45,-81.3),'staug':(29.7,-81.6,30.1,-81.2),'orangepark':(29.9,-81.95,30.15,-81.6),
'naples':(25.9,-81.85,26.3,-81.6),'bonita':(26.3,-81.9,26.48,-81.6),'ftmyers':(26.48,-82.0,26.75,-81.6),'capecoral':(26.5,-82.3,26.8,-81.95),'puntagorda':(26.8,-82.4,27.05,-81.9),
'melbourne':(27.8,-80.9,28.3,-80.4),'cocoa':(28.3,-80.95,28.7,-80.5),'vero':(27.2,-80.7,27.8,-80.2),'gainesville':(29.5,-82.6,29.8,-82.2),'ocala':(28.8,-82.4,29.35,-81.9),'spring':(28.4,-82.7,28.95,-82.2),
'tally':(30.3,-84.45,30.6,-84.1),'pensacola':(30.3,-87.4,30.65,-87.0),'destin':(30.35,-86.7,30.6,-86.1),'panama':(30.05,-85.9,30.35,-85.4),'lake':(28.7,-82.0,28.95,-81.6)}
left=[t for t in T if not os.path.exists(f'osm_{t}.json')]
for a in range(15):
    for t in left[:]:
        q='[out:json][timeout:25][maxsize:67108864][bbox:%s,%s,%s,%s];('%T[t]+'nwr[~"^(office|craft|industrial|healthcare)$"~"."][name][website];nwr[shop~"'+S+'"][name][website];nwr[amenity~"^(clinic|doctors|dentist|veterinary)$"][name][website];);out center tags;'
        st=''
        try:
            r=requests.post('https://overpass-api.de/api/interpreter',data={'data':q},headers={'User-Agent':'business-research-script/1.0'},timeout=45)
            st=r.status_code
            if r.ok and 'remark' not in r.json():
                e=r.json()['elements']; json.dump(e,open(f'osm_{t}.json','w')); left.remove(t); print(t,len(e),flush=True)
            elif r.ok: print(t,'incomplete:',r.json()['remark'][:80],flush=True)
        except Exception as e: st=type(e).__name__
        if st!=200: print(t,st,end=' ',flush=True)
        time.sleep(12 if st==429 else 3)
    if not left: break
print('missing',left)
