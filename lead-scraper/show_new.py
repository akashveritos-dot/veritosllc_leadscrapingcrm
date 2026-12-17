import json,os
seen=set(json.load(open('seen.json'))) if os.path.exists('seen.json') else set()
R=json.load(open('rows.json',encoding='utf-8'))
for r in R:
    if r[5] not in seen: print(ascii(f"{r[9]}|{r[1][:44]}|{r[2] if '(' in r[2] else '-'}|{r[3][:36]}|{r[7][-28:]}|{r[10][:45]}"))
json.dump([r[5] for r in R],open('seen.json','w'))
