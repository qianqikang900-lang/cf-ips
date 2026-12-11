#!/usr/bin/env python3
"""合并 result-v6.csv + result-v6-ext.csv -> cloudflare_ips_v6.txt 上传 cf-ips。"""
import base64, csv, json, re, urllib.request
from pathlib import Path

CITY = {"LAX": "美国洛杉矶", "NRT": "日本东京", "HKG": "中国香港", "SIN": "新加坡",
        "AMS": "荷兰阿姆斯特丹", "MAA": "印度金奈", "FRA": "德国法兰克福", "SJC": "美国圣何塞"}
seen, rows = set(), []
for fn in ("/opt/yx/data/result-v6.csv", "/opt/yx/data/result-v6-ext.csv"):
    try:
        f = open(fn, encoding="utf-8-sig")
    except FileNotFoundError:
        continue
    with f:
        for r in csv.DictReader(f):
            ip = r.get("IP 地址") or list(r.values())[0]
            if ip in seen:
                continue
            seen.add(ip)
            lat = re.sub(r"[^0-9.]", "", str(r.get("平均延迟", "")))
            spd = float(r.get("下载速度(MB/s)") or 0)
            colo = r.get("地区码", "")
            rows.append((spd, f"[{ip}]:443#{CITY.get(colo, colo)}-{round(float(lat)) if lat else 0}ms-{spd}MB/s"))
rows.sort(key=lambda x: -x[0])
content = "\n".join(x[1] for x in rows[:20]) + "\n"
token = None
for line in Path("/opt/proxyip/github.env").read_text().splitlines():
    m = re.search(r"github_pat_[A-Za-z0-9_]+", line)
    if m:
        token = m.group(0)
H = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
API = "https://api.github.com/repos/qianqikang900-lang/cf-ips/contents/cloudflare_ips_v6.txt"
sha = None
try:
    with urllib.request.urlopen(urllib.request.Request(API, headers=H), timeout=30) as r:
        sha = json.load(r)["sha"]
except Exception:
    pass
body = {"message": "update cloudflare_ips_v6.txt",
        "content": base64.b64encode(content.encode()).decode()}
if sha:
    body["sha"] = sha
req = urllib.request.Request(API, method="PUT", headers=H, data=json.dumps(body).encode())
with urllib.request.urlopen(req, timeout=30) as r:
    print("uploaded v6", r.status, min(len(rows), 20), "rows")
