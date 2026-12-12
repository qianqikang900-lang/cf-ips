#!/usr/bin/env python3
"""Fold the latest self-scan result into the 7-day rolling JP pool and
upload the pool to the cf-ips repo as selfscan_jp.txt.
- /work/jp_self.txt (latest scan output) is archived as /work/pool/<date>.txt
  (date = the file's mtime, i.e. when the scan ran).
- Day files older than 7 days are pruned.
- /work/jp_pool.txt = sorted union of the remaining day files.
- The pool is uploaded via the GitHub Contents API (token from /opt/proxyip/github.env).
Stdlib only. Publishes/merges files only; does not scan anything.
"""
import base64, datetime, json, os, sys, time, urllib.request, urllib.error

REPO = 'qianqikang900-lang/cf-ips'
DST = 'selfscan_jp.txt'
WORK = '/opt/selfscan'
POOL_DIR = os.path.join(WORK, 'pool')
KEEP_DAYS = 7

def load_token():
    try:
        text = open('/opt/proxyip/github.env').read()
    except Exception as e:
        print(f'cannot read /opt/proxyip/github.env: {e}'); sys.exit(1)
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        val = line.split('=', 1)[1].strip().strip('"').strip("'") if '=' in line else line
        if val.startswith(('ghp_', 'github_pat_')):
            return val
    print('no token found in /opt/proxyip/github.env'); sys.exit(1)

def read_ips(path):
    ips = set()
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                ips.add(line)
    return ips

def main():
    os.makedirs(POOL_DIR, exist_ok=True)
    src = os.path.join(WORK, 'jp_self.txt')
    if os.path.exists(src) and os.path.getsize(src) > 0:
        day = datetime.date.fromtimestamp(os.path.getmtime(src)).strftime('%Y%m%d')
        dest = os.path.join(POOL_DIR, day + '.txt')
        ips = read_ips(src)
        with open(dest, 'w') as f:
            f.write(''.join(ip + '\n' for ip in sorted(ips)))
        print(f'archived {len(ips)} IPs -> pool/{day}.txt')
    else:
        print('no new jp_self.txt to fold in')

    cutoff = datetime.date.today() - datetime.timedelta(days=KEEP_DAYS - 1)
    pool = set()
    kept = []
    for name in sorted(os.listdir(POOL_DIR)):
        if not (name.endswith('.txt') and len(name) == 12):
            continue
        try:
            d = datetime.datetime.strptime(name[:8], '%Y%m%d').date()
        except ValueError:
            continue
        path = os.path.join(POOL_DIR, name)
        if d < cutoff:
            os.remove(path)
            print(f'pruned pool/{name} (older than {KEEP_DAYS} days)')
            continue
        day_ips = read_ips(path)
        pool |= day_ips
        kept.append(f'{name}: {len(day_ips)}')
    print('day files kept: ' + (', '.join(kept) if kept else 'none'))

    pool_path = os.path.join(WORK, 'jp_pool.txt')
    with open(pool_path, 'w') as f:
        f.write(''.join(ip + '\n' for ip in sorted(pool)))
    print(f'jp_pool.txt: {len(pool)} unique IPs')
    if not pool:
        print('pool is empty, upload skipped'); return

    token = load_token()
    content = open(pool_path, 'rb').read()
    api = f'https://api.github.com/repos/{REPO}/contents/{DST}'
    headers = {'Authorization': f'Bearer {token}', 'User-Agent': 'selfscan-pool',
               'Accept': 'application/vnd.github+json'}
    sha = None
    try:
        req = urllib.request.Request(api, headers=headers)
        with urllib.request.urlopen(req, timeout=30) as resp:
            sha = json.loads(resp.read())['sha']
    except urllib.error.HTTPError as e:
        if e.code != 404:
            print(f'GET failed: HTTP {e.code}'); sys.exit(1)
    payload = {'message': f'selfscan pool: {len(pool)} JP IPs (7d rolling)',
               'content': base64.b64encode(content).decode()}
    if sha:
        payload['sha'] = sha
    req = urllib.request.Request(api, data=json.dumps(payload).encode(),
                                 headers={**headers, 'Content-Type': 'application/json'},
                                 method='PUT')
    with urllib.request.urlopen(req, timeout=30) as resp:
        print(f'uploaded -> {REPO}/{DST} (HTTP {resp.status})')

if __name__ == '__main__':
    main()
