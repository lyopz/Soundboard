"""Sound-only GitHub exchange. No shared executable or configuration is loaded."""
import hashlib, io, json, os, re, wave, urllib.request
from pathlib import Path

REPO = 'lyopz/Soundboard'
BRANCH = 'main'
VERSION=(1,0,1)
RATE=48000
MAX_BYTES=1_500_000
MAX_CLIPS=500
HEX = re.compile(r'[a-f0-9]{64}\Z')
SAFE_TEXT = re.compile(r'[\x20-\x7e\u0080-\uffff]{1,80}\Z')

BASE='https://raw.githubusercontent.com/lyopz/Soundboard/main/shared'
def download(url,limit):
    req=urllib.request.Request(url,headers={'User-Agent':'Soundboard/1.0'})
    with urllib.request.urlopen(req,timeout=20) as r:
        if r.geturl()!=url:raise ValueError('Unexpected download redirect')
        data=r.read(limit+1)
    if len(data)>limit:raise ValueError('Remote file exceeds size limit')
    return data

def check_release():
    url='https://api.github.com/repos/lyopz/Soundboard/releases/latest'
    d=json.loads(download(url,500000))
    version=d.get('tag_name','')
    if not re.fullmatch(r'v[0-9]+\.[0-9]+\.[0-9]+',version):return None
    latest=tuple(int(x) for x in version[1:].split('.'))
    link=d.get('html_url','')
    if link!='https://github.com/'+REPO+'/releases/tag/'+version:return None
    if latest>VERSION:return version,link
    return None

def validate_wav(data):
    if not isinstance(data,bytes) or not 44<=len(data)<=MAX_BYTES:raise ValueError('Invalid audio size')
    with wave.open(io.BytesIO(data),'rb') as w:
        if w.getnchannels()!=1 or w.getsampwidth()!=2 or w.getframerate()!=RATE or w.getcomptype()!='NONE':
            raise ValueError('Only mono 48 kHz PCM16 WAV is accepted')
        n=w.getnframes()
        if not 0<n<=RATE*15:raise ValueError('Audio must be 15 seconds or shorter')
        pcm=w.readframes(n)
        if len(pcm)!=n*2:raise ValueError('Incomplete WAV')
        # Canonical header prevents hidden payloads; a WAV is data only.
        out=io.BytesIO()
        with wave.open(out,'wb') as x:
            x.setnchannels(1);x.setsampwidth(2);x.setframerate(RATE);x.writeframes(pcm)
        if out.getvalue()!=data:raise ValueError('Noncanonical WAV')
        return round(n/RATE,2)

def entry(data,label,category='shared'):
    seconds=validate_wav(data)
    label=str(label).strip()[:80];category=str(category).strip()[:20]
    if not SAFE_TEXT.fullmatch(label) or not SAFE_TEXT.fullmatch(category):raise ValueError('Invalid label or category')
    hexdigest=hashlib.sha256(data).hexdigest()
    return dict(sha256=hexdigest,label=label,category=category,seconds=seconds)

def validate_entry(obj,digest,data):
    if not isinstance(obj,dict) or set(obj)!={'sha256','label','category','seconds'}:raise ValueError('Invalid shared entry')
    if not HEX.fullmatch(digest) or obj['sha256']!=digest or hashlib.sha256(data).hexdigest()!=digest:raise ValueError('SHA-256 mismatch')
    e=entry(data,obj['label'],obj['category'])
    if e!=obj:raise ValueError('Invalid metadata')
    return e

def fetch_shared(existing=None):
    listing=json.loads(download(BASE+'/manifest.json',512000))
    if not isinstance(listing,list) or len(listing)>MAX_CLIPS:raise ValueError('Shared library exceeds supported size')
    result=[];seen=set()
    for obj in listing:
        digest=obj.get('sha256','')
        if not HEX.fullmatch(digest) or digest in seen:raise ValueError('Invalid shared digest')
        seen.add(digest)
        if existing and digest in existing:continue
        data=download(BASE+'/clips/'+digest+'.wav',MAX_BYTES)
        e=validate_entry(obj,digest,data)
        result.append((e,data))
    return result

def install_clips(rows,clipdir,clips):
    existing={}
    for r in rows:
        p=clipdir/(r['id']+'.wav')
        if p.is_file(): existing[hashlib.sha256(p.read_bytes()).hexdigest()]=r['id']
    added=0
    for e,data in clips:
        digest=e['sha256'];validate_entry(e,digest,data)
        if digest in existing:continue
        ident='shared_'+digest
        out=clipdir/(ident+'.wav')
        # A manually removed sound remains on disk; don't re-add it during update.
        if out.exists():continue
        tmp=out.with_suffix('.new')
        tmp.write_bytes(data);tmp.replace(out)
        rows.append(dict(id=ident,label=e['label'],category=e['category'],seconds=e['seconds']))
        existing[digest]=ident;added+=1
    return added
