import hmac, os, re, secrets, shutil, tempfile, threading, time
from pathlib import Path
from urllib.parse import parse_qsl, urlencode
import libtorrent as lt
import requests
from requests_toolbelt import MultipartEncoder, MultipartEncoderMonitor
from aiohttp import web

ROOT = Path(__file__).resolve().parent
KEY = os.environ['ABYSS_API_KEY']
AUTH_TOKEN = os.environ['UI_TOKEN'].encode()
if not KEY or len(AUTH_TOKEN)<12:
    raise ValueError('Kiểm tra Secrets')
def storage(root=Path('/'), env=None):
    env = os.environ if env is None else env
    if 'KAGGLE_KERNEL_RUN_TYPE' in env or (root/'kaggle/working').is_dir() or (root/'kaggle/temp').is_dir():
        platform, base = 'Kaggle', root/'kaggle/temp'
    elif 'COLAB_RELEASE_TAG' in env or 'COLAB_BACKEND_VERSION' in env or (root/'content').is_dir():
        platform, base = 'Colab', root/'content'
    else:
        platform, base = 'Local', Path(tempfile.gettempdir())
    folder = base/'ponta-upload'/'downloads'
    try:
        folder.mkdir(parents=True,exist_ok=True,mode=0o700)
        with tempfile.TemporaryFile(dir=folder) as probe:
            probe.write(b'ok')
            probe.flush()
    except OSError as exc:
        raise RuntimeError(f'Không ghi được vào {folder}: {exc}') from exc
    return platform,folder.resolve()

PLATFORM,DOWNLOAD_DIR=storage()
jobs = []
lock = threading.RLock()
wake = threading.Event()

class Problem(Exception):
    pass

def update(j, **fields):
    with lock:
        j.update(fields)

def check(j):
    if j['stop']:
        raise Problem('Đã hủy')

def clean(uri):
    if not uri.startswith('magnet:?') or len(uri)>8192:
        raise ValueError
    pairs = [(k,v) for k,v in parse_qsl(uri[8:]) if k=='xt' and re.fullmatch(
        r'urn:(?:btih:(?:[a-fA-F0-9]{40}|[a-zA-Z2-7]{32})|btmh:1220[a-fA-F0-9]{64})',v)]
    if not pairs:
        raise ValueError
    trusted={"udp://tracker.opentrackr.org:1337/announce","udp://open.stealth.si:80/announce","udp://tracker.torrent.eu.org:451/announce"}
    pairs.extend(("tr",v) for k,v in parse_qsl(uri[8:]) if k=="tr" and v in trusted)
    uri = 'magnet:?'+urlencode(pairs)
    lt.parse_magnet_uri(uri)
    return uri

def download(j, folder):
    ses = lt.session({'alert_mask':int(lt.alert.category_t.storage_notification),'enable_lsd':False,'enable_upnp':False,'enable_natpmp':False,
                      'connections_limit':100,'enable_dht':True})
    params = lt.parse_magnet_uri(j['uri'])
    params.save_path = str(folder)
    params.flags &= ~(lt.torrent_flags.auto_managed | lt.torrent_flags.paused)
    params.flags |= lt.torrent_flags.default_dont_download
    handle = ses.add_torrent(params)
    try:
        start = time.monotonic()
        while True:
            check(j)
            status = handle.status()
            if status.errc.value():
                raise Problem('Lỗi torrent hoặc ổ đĩa')
            if status.has_metadata:
                break
            if time.monotonic()-start > 180:
                raise Problem('Không lấy được metadata trong 3 phút. Kiểm tra DHT và nguồn chia sẻ.')
            time.sleep(.5)
        info = handle.torrent_file()
        files = info.files()
        choices = []
        for i in range(files.num_files()):
            path = Path(files.file_path(i))
            if path.is_absolute() or '..' in path.parts or files.file_flags(i)&lt.file_storage.flag_symlink:
                raise Problem('Đường dẫn không an toàn')
            if path.suffix.lower() in ('.mp4','.mkv') and files.file_size(i)>0:
                choices.append((files.file_size(i),i,path))
        if not choices:
            raise Problem('Không có video MP4 hoặc MKV')
        size, idx, path = max(choices)
        if shutil.disk_usage(folder).free < size + 2*info.piece_length()+256*1024**2:
            raise Problem('Không đủ dung lượng trống')
        update(j, name=path.name, size=size, phase='down')
        priorities = [0]*files.num_files()
        priorities[idx] = 7
        handle.prioritize_files(priorities)
        last, previous = time.monotonic(), 0
        while True:
            check(j)
            s = handle.status()
            if s.errc.value():
                raise Problem('Lỗi tải video hoặc ghi đĩa')
            done = handle.file_progress()[idx]
            update(j, done=done, speed=s.download_payload_rate, peers=s.num_peers)
            if done==size and s.is_finished and handle.file_priority(idx)>0:
                break
            if done>previous:
                last, previous = time.monotonic(), done
            if time.monotonic()-last>600:
                raise Problem('Không có tiến triển trong 10 phút')
            time.sleep(.75)
        handle.pause()
        handle.flush_cache()
        deadline=time.monotonic()+60
        while not any(isinstance(a,lt.cache_flushed_alert) for a in ses.pop_alerts()):
            check(j)
            if time.monotonic()>deadline:
                raise Problem('Hết thời gian ghi đĩa')
            time.sleep(.2)
        target = (folder/path).resolve()
        if folder not in target.parents or target.stat().st_size!=size:
            raise Problem('Kích thước video không khớp')
        return target
    finally:
        ses.remove_torrent(handle)

def upload(j, path):
    update(j,phase='up',done=0,speed=0,peers=0)
    with path.open('rb') as file:
        body = MultipartEncoder(fields={'file':(path.name,file,'application/octet-stream')})
        last, prev = time.monotonic(), 0
        def progress(m):
            nonlocal last,prev
            check(j)
            now = time.monotonic()
            if now-last>=.35 or m.bytes_read==m.len:
                n = min(file.tell(),j['size'])
                update(j, done=n, speed=(n-prev)/max(.001,now-last))
                last,prev = now,n
                if m.bytes_read==m.len:
                    update(j,phase='verify',speed=0)
        response = requests.post('https://up.abyss.to/'+KEY,
            data=MultipartEncoderMonitor(body,progress),
            headers={'Content-Type':body.content_type},timeout=(15,180),allow_redirects=False)
        if not response.ok:
            raise Problem(f'Abyss HTTP {response.status_code}')
        try:
            slug = response.json()['slug']
            if not re.fullmatch('[a-zA-Z0-9_-]+',slug):
                raise ValueError
        except (ValueError,TypeError,KeyError):
            raise Problem('Thiếu mã video. Kiểm tra Abyss trước khi thử lại.')
        update(j,phase='ok',url='https://abyssplayer.com/'+slug)

def worker():
    while True:
        wake.wait()
        with lock:
            j = next((x for x in jobs if x['phase']=='wait'),None)
            if not j:
                wake.clear()
                continue
            j['phase']='meta'
        try:
            with tempfile.TemporaryDirectory(prefix='ponta-',dir=DOWNLOAD_DIR) as tmp:
                target = download(j,Path(tmp).resolve())
                check(j)
                upload(j,target)
        except Exception as e:
            if j['phase']!='ok':
                update(j,phase='cancel' if j['stop'] else 'error',
                       message='Đã hủy' if j['stop'] else str(e) if isinstance(e,Problem)
                       else 'Lỗi '+type(e).__name__+' · Kiểm tra kết nối và dung lượng')
        finally:
            update(j,speed=0,uri='')

async def endpoint(r):
    if not hmac.compare_digest(r.headers.get('Authorization','').encode(),b'Bearer '+AUTH_TOKEN):
        raise web.HTTPUnauthorized()
    with lock:
        if r.method=='POST':
            data=await r.json()
            if 'cancel' in data:
                for j in jobs:
                    if j['id']==data['cancel'] and j['phase'] in ('wait','meta','down','up'):
                        j['stop']=True
                        if j['phase']=='wait':
                            j.update(phase='cancel',uri='')
            else:
                try:
                    uri=clean(data['uri'].strip())
                except Exception:
                    raise web.HTTPBadRequest()
                if any(x['uri']==uri for x in jobs):
                    raise web.HTTPConflict()
                if sum(bool(x['uri']) for x in jobs)>=10:
                    raise web.HTTPTooManyRequests()
                jobs.append(dict(id=secrets.token_hex(5),uri=uri,phase='wait',stop=False,
                                 size=0,done=0,speed=0,name='Video '+str(len(jobs)+1)))
                if len(jobs)>100:
                    jobs.remove(next(x for x in jobs if not x['uri']))
                wake.set()
        return web.json_response(dict(platform=PLATFORM,folder=str(DOWNLOAD_DIR),free=shutil.disk_usage(DOWNLOAD_DIR).free,
            jobs=[{k:v for k,v in x.items() if k!='uri'} for x in jobs]))

@web.middleware
async def headers(r,handler):
    resp=await handler(r)
    resp.headers.update({'Cache-Control':'no-store','Content-Security-Policy':
        "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'"})
    return resp

async def asset(r):
    return web.FileResponse(ROOT/'ui'/(r.path[1:] or 'index.html'))

app=web.Application(middlewares=[headers],client_max_size=16384)
for path in ['/','/app.js','/style.css']:
    app.router.add_get(path,asset)
app.router.add_get('/jobs',endpoint)
app.router.add_post('/jobs',endpoint)
if __name__=='__main__':
    threading.Thread(target=worker,daemon=True).start()
    web.run_app(app,host='127.0.0.1',port=int(os.getenv('PORT','18080')))
