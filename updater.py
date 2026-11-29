import hashlib, json, re, tempfile, urllib.request, subprocess
from pathlib import Path

VERSION = (1, 0, 1)

def repository(path):
    value = Path(path).read_text(encoding='utf-8-sig').strip()
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', value):
        raise ValueError('update_repo.txt에 GitHub OWNER/REPO를 입력하세요.')
    return value

def request(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent':'DMZ-Tracker-Updater'}), timeout=30)

def latest(repo):
    with request(f'https://api.github.com/repos/{repo}/releases/latest') as r:
        data=json.load(r)
    tag=data['tag_name']
    if re.fullmatch(r'v[0-9]+',tag):
        return None  # Legacy releases, including the v23 migration bridge.
    match=re.fullmatch(r'v([0-9]+)\.([0-9]+)\.([0-9]+)',tag)
    if not match: raise ValueError('지원하지 않는 릴리스 태그')
    parts=tuple(map(int,match.groups()))
    if parts<=VERSION: return None
    version='.'.join(map(str,parts))
    name=f'DMZ_Tracker_Setup_{version}.exe'
    asset=next(a for a in data['assets'] if a['name']==name)
    digest=asset.get('digest') or ''
    if not re.fullmatch(r'sha256:[a-fA-F0-9]{64}',digest): raise ValueError('릴리스 SHA256 정보가 없습니다.')
    url=asset['browser_download_url']
    if url!=f'https://github.com/{repo}/releases/download/{tag}/{name}': raise ValueError('다운로드 주소 불일치')
    return version,url,digest[7:].lower()

def download(info):
    version,url,digest=info
    folder=Path(tempfile.mkdtemp(prefix='DMZ-update-'))
    path=folder/f'DMZ_Tracker_Setup_{version}.exe'
    h=hashlib.sha256()
    with request(url) as r, path.open('wb') as f:
        while True:
            chunk=r.read(1024*1024)
            if not chunk: break
            h.update(chunk); f.write(chunk)
    if h.hexdigest()!=digest:
        path.unlink(); raise ValueError('SHA256 불일치: 설치 취소')
    return path
