#!/bin/sh
exec >> /opt/yx/data/run.log 2>&1
echo "=== $(date) run.sh start ==="
# fold selfscan pool if fresh
if [ -f /opt/selfscan/jp_self.txt ]; then
  if [ ! -f /opt/selfscan/.pool-stamp ] || [ -n "$(find /opt/selfscan/jp_self.txt -newer /opt/selfscan/.pool-stamp 2>/dev/null)" ]; then
    python3 /opt/selfscan/pool.py && touch /opt/selfscan/.pool-stamp
  fi
fi
cd /opt/yx/data
wget -q -T 30 -O jp-bestcf.txt https://bestcf.pages.dev/random-region/JP/all.txt
wget -q -T 30 -O us-bestcf.txt https://bestcf.pages.dev/random-region/US/all.txt
wget -q -T 30 -O selfscan_jp.txt https://raw.githubusercontent.com/qianqikang900-lang/cf-ips/main/selfscan_jp.txt
for r in jp us; do
  if [ "$r" = jp ]; then cat jp-bestcf.txt selfscan_jp.txt > cand-jp-raw.txt; else cp us-bestcf.txt cand-us-raw.txt; fi
  sed 's/#.*//' cand-$r-raw.txt | grep -E '^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+' | cut -d: -f1 | sort -u > cand-$r.txt
  echo "$r candidates $(wc -l < cand-$r.txt)"
  docker exec yx-tools yx test -f /data/cand-$r.txt -n 20 -sl 2 -o /data/result-$r.csv
done
python3 /opt/yx/upload_v4.py
echo "=== $(date) run.sh done ==="
