#!/bin/sh
# 每日 IPv6 优选（官方段 + Joname/CFYes 榜单）+ 上传 cf-ips
cd /opt/yx/data
for u in https://bestcf.tools12345.com/cfyes/ipv6.txt https://raw.githubusercontent.com/joname1/BestCFip/refs/heads/main/ipv6.txt; do wget -T 10 -t 1 -qO- "$u"; echo; done | grep -oE '\[[0-9a-fA-F:]+\]' | tr -d '[]' | sort -u > v6-ext.txt
docker exec yx-tools yx test -ipv6 -n 20 -sl 2 -o /data/result-v6.csv >> /opt/yx/run-v6.log 2>&1
docker exec yx-tools yx test -f /data/v6-ext.txt -n 20 -sl 1 -o /data/result-v6-ext.csv >> /opt/yx/run-v6.log 2>&1
python3 /opt/yx/upload_v6.py >> /opt/yx/run-v6.log 2>&1
