"""Opt-in Windows self-update from the official Soundboard GitHub release only.

The updater downloads a hash-verified public release ZIP and extracts only the
application EXE. It never launches Setup.exe, installs drivers, or touches the
user's catalog or audio. The local current EXE is the update helper.
"""
import hashlib,json,os,re,shutil,stat,subprocess,sys,tempfile,time,urllib.parse,urllib.request,zipfile
from pathlib import Path,PurePosixPath
import shared

MAX_ZIP=100*1024*1024
MAX_UNCOMPRESSED=160*1024*1024
HEX=re.compile(r'[0-9a-f]{64}\Z')
VERSION_RE=re.compile(r'v[0-9]+\.[0-9]+\.[0-9]+\Z')
ASSET_HOSTS={'github.com','release-assets.githubusercontent.com','objects.githubusercontent.com'}

def release_info(data):
    tag=data.get('tag_name','')
    if not isinstance(tag,str) or not VERSION_RE.fullmatch(tag):return None
    if tuple(int(x) for x in tag[1:].split('.'))<=shared.VERSION:return None
    page=f'https://github.com/{shared.REPO}/releases/tag/{tag}'
    if data.get('html_url')!=page or data.get('draft') or data.get('prerelease'):return None
    name=f'Soundboard-Windows-x64-{tag}.zip'
    expected=f'https://github.com/{shared.REPO}/releases/download/{tag}/{name}'
    result=dict(version=tag,page=page,asset=None)
    assets=[a for a in data.get('assets',[]) if a.get('name')==name]
    if len(assets)!=1:return result
    a=assets[0];digest=a.get('digest','')
    size=a.get('size')
    if (a.get('browser_download_url')==expected and isinstance(size,int) and 0<size<=MAX_ZIP
            and isinstance(digest,str) and digest.startswith('sha256:') and HEX.fullmatch(digest[7:])):
        result['asset']=dict(url=expected,size=size,sha256=digest[7:],name=name)
    return result

def check_release():
    return release_info(json.loads(shared.download(f'https://api.github.com/repos/{shared.REPO}/releases/latest',500000)))

def digest_file(path):
    h=hashlib.sha256()
    with open(path,'rb') as r:
        for b in iter(lambda:r.read(1024*1024),b''):h.update(b)
    return h.hexdigest()

def safe_https(url):
    p=urllib.parse.urlsplit(url)
    return p.scheme=='https' and p.hostname in ASSET_HOSTS and p.port in (None,443) and not p.username and not p.password

class LimitedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not safe_https(newurl):raise ValueError('Update download redirected to an unapproved host')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def download_asset(info,path,progress=lambda done,total:None):
    a=info['asset'];tag=info['version']
    name=f'Soundboard-Windows-x64-{tag}.zip'
    expected=f'https://github.com/{shared.REPO}/releases/download/{tag}/{name}'
    if not VERSION_RE.fullmatch(tag) or a['name']!=name or a['url']!=expected or not HEX.fullmatch(a['sha256']) or not 0<a['size']<=MAX_ZIP:raise ValueError('Unsupported release asset')
    req=urllib.request.Request(expected,headers={'User-Agent':'Soundboard/1.0.10'})
    opener=urllib.request.build_opener(LimitedRedirect())
    total=0;h=hashlib.sha256()
    with opener.open(req,timeout=45) as r,open(path,'wb') as f:
        if not safe_https(r.geturl()):raise ValueError('Unexpected download host')
        while True:
            b=r.read(1024*1024)
            if not b:break
            total+=len(b)
            if total>a['size']:raise ValueError('Update exceeded published size')
            h.update(b);f.write(b);progress(total,a['size'])
    if total!=a['size'] or h.hexdigest()!=a['sha256']:raise ValueError('Release size or SHA-256 did not match GitHub metadata')

def extract_app(archive,out):
    total=0;seen=set();app=None
    with zipfile.ZipFile(archive) as z:
        for item in z.infolist():
            name=item.filename;p=PurePosixPath(name)
            if ('\\' in name or ':' in name or p.is_absolute() or '..' in p.parts or not p.parts
                or name.casefold() in seen or stat.S_ISLNK(item.external_attr>>16)):raise ValueError('Unsafe release archive')
            seen.add(name.casefold());total+=item.file_size
            if total>MAX_UNCOMPRESSED:raise ValueError('Release archive is too large')
            if name=='Soundboard.exe' and not item.is_dir():app=item
        if app is None or not 2<app.file_size<=MAX_ZIP:raise ValueError('Release has no valid application executable')
        with z.open(app) as r,open(out,'wb') as w:
            if r.read(2)!=b'MZ':raise ValueError('Application is not a Windows executable')
            w.write(b'MZ')
            shutil.copyfileobj(r,w,1024*1024)
    if out.stat().st_size!=app.file_size:raise ValueError('App extraction size mismatch')
    return digest_file(out)

def allowed_target(path):
    root=(Path(os.environ['LOCALAPPDATA'])/'Programs'/'Soundboard').resolve()
    p=Path(path).resolve()
    if p.parent!=root or not re.fullmatch(r'Soundboard(?:[-_]?v?[0-9]+\.[0-9]+\.[0-9]+)?\.exe',p.name,re.I) or not p.is_file():raise ValueError('In-app updates require the installed Soundboard application. Use the official release page for portable copies.')
    return p

def stage_release(info,root,target,progress=lambda done,total:None):
    target=allowed_target(target)
    base=Path(root)/'updates';base.mkdir(exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix='stage-',dir=base)).resolve()
    archive=stage/'release.zip';fresh=stage/'Soundboard.new.exe'
    download_asset(info,archive,progress)
    exe_hash=extract_app(archive,fresh)
    archive.unlink()
    shutil.copy2(target,stage/'Updater.exe')
    meta=dict(target=str(target),pid=os.getpid(),version=info['version'],exe_sha256=exe_hash)
    (stage/'update.json').write_text(json.dumps(meta),encoding='utf8')
    return stage

def wait_for_pid(pid):
    import ctypes
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.OpenProcess.argtypes=[ctypes.c_ulong,ctypes.c_int,ctypes.c_ulong];k.OpenProcess.restype=ctypes.c_void_p
    k.WaitForSingleObject.argtypes=[ctypes.c_void_p,ctypes.c_ulong];k.WaitForSingleObject.restype=ctypes.c_ulong
    k.CloseHandle.argtypes=[ctypes.c_void_p]
    handle=k.OpenProcess(0x00100000,False,pid)
    if handle:
        try:
            if k.WaitForSingleObject(handle,45000)!=0:raise RuntimeError('Soundboard did not close in time; update cancelled')
        finally:k.CloseHandle(handle)

def atomic_replace(src,dst):
    deadline=time.monotonic()+30
    while True:
        try:os.replace(src,dst);return
        except PermissionError:
            if time.monotonic()>deadline:raise
            time.sleep(.25)

def apply_update(stage,root):
    stage=Path(stage).resolve();base=(Path(root)/'updates').resolve()
    if stage.parent!=base or not stage.name.startswith('stage-'):raise ValueError('Invalid staging path')
    if Path(sys.executable).resolve()!=stage/'Updater.exe':raise ValueError('Updater must run from verified staging directory')
    meta=json.loads((stage/'update.json').read_text(encoding='utf8'))
    target=allowed_target(meta['target'])
    fresh=stage/'Soundboard.new.exe';previous=stage/'previous.exe';log=stage/'result.txt'
    if not HEX.fullmatch(meta['exe_sha256']) or digest_file(fresh)!=meta['exe_sha256']:raise ValueError('Staged application checksum changed')
    if not VERSION_RE.fullmatch(meta['version']) or tuple(int(x) for x in meta['version'][1:].split('.'))<=shared.VERSION:raise ValueError('Invalid staged version')
    replaced=False
    try:
        wait_for_pid(int(meta['pid']))
        shutil.copy2(target,previous)
        atomic_replace(fresh,target);replaced=True
        env=os.environ.copy();env['SOUNDBOARD_DATA']=str(stage/'self-test-data')
        test=subprocess.run([str(target),'--self-test'],env=env,timeout=45,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if test.returncode!=0 or not (stage/'self-test-data'/'catalog.json').exists():raise RuntimeError('Updated app failed startup check')
        log.write_text('Update installed successfully; prior executable backed up.',encoding='utf8')
        subprocess.Popen([str(target)])
    except Exception as exc:
        if replaced:atomic_replace(previous,target)
        try:subprocess.Popen([str(target)])
        except Exception:pass
        log.write_text('Update failed; prior app retained/restored: '+str(exc),encoding='utf8')
        raise

def launch_helper(stage):
    subprocess.Popen([str(Path(stage)/'Updater.exe'),'--apply-update',str(stage)],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
