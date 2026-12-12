#!/usr/bin/env python3
import base64, csv, json, re, sys, urllib.request
CITY={'NRT':'日本东京成田','HND':'日本东京羽田','KIX':'日本大阪','LAX':'美国洛杉矶','SJC':'美国圣何塞','SFO':'美国旧金山','ORD':'美国芝加哥','DFW':'美国达拉斯','ATL':'美国亚特兰大','EWR':'美国纽瓦克','IAD':'美国阿什本','SEA':'美国西雅图','DEN':'美国丹佛','MIA':'美国迈阿密','PHX':'美国凤凰城','LAS':'美国拉斯维加斯','PDX':'美国波特兰','SLC':'美国盐湖城','MSP':'美国明尼阿波利斯','DTW':'美国底特律','BOS':'美国波士顿','CLT':'美国夏洛特','IAH':'美国休斯顿','PHL':'美国费城'}
def token():
    t=open('/opt/proxyip/github.env').read()
    m=re.search(r'github_pat_[A-Za-z0-9_]+|ghp_[A-Za-z0-9]+',t)
    return m.group(0)
def put(name,text):
    tok=token(); url=f'https://api.github.com/repos/qianqikang900-lang/cf-ips/contents/{name}'
    sha=None
    try:
        req=urllib.request.Request(url,headers={'Authorization':f'Bearer {tok}','Accept':'application/vnd.github+json'})
        sha=json.load(urllib.request.urlopen(req,timeout=30))['sha']
    except Exception: pass
    body={'message':f'update {name}','content':base64.b64encode(text.encode()).decode()}
    if sha: body['sha']=sha
    req=urllib.request.Request(url,data=json.dumps(body).encode(),method='PUT',headers={'Authorization':f'Bearer {tok}','Accept':'application/vnd.github+json','Content-Type':'application/json'})
    print(name,urllib.request.urlopen(req,timeout=30).status)
for region in ['jp','us']:
    rows=[]
    with open(f'/opt/yx/data/result-{region}.csv',encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            ip=r.get('IP 地址') or list(r.values())[0]
            colo=(r.get('地区码') or '').strip()
            lat=r.get('平均延迟') or ''
            spd=r.get('下载速度(MB/s)') or ''
            try: spd_f=float(re.sub(r'[^0-9.]','',str(spd)))
            except: continue
            if spd_f<=0: continue
            lat_s=re.sub(r'[^0-9.]','',str(lat))
            city=CITY.get(colo,colo or region.upper())
            rows.append((spd_f,f"{ip}:443#{city}-{round(float(lat_s)) if lat_s else 0}ms-{spd_f:.2f}MB/s"))
    rows.sort(reverse=True)
    text='\n'.join(x[1] for x in rows[:20])+'\n'
    print(region,len(rows[:20]))
    if rows: put(f'cloudflare_ips_{region}.txt',text)
