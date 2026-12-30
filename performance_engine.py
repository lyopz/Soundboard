"""Local performance-pad boards, non-destructive nested bounces and sampler controls."""
import hashlib,json,math,re,uuid,wave
from pathlib import Path
import numpy as np
import beat_engine as be

SLOTS=64
BOUNCE_ID=re.compile(r'bounce_[a-f0-9]{32}\Z')
DEFAULT_KNOBS=dict(gain=1.,pitch=0.,lowpass=20000.,decay=100.)
DEFAULT_MASTER=.65
KIT_NAMES=('Kick','Snare','Clap','Closed Hat','Open Hat','Tom','Rim','Shaker')

def safe_knobs(v=None):
    v=v or {}
    return dict(gain=be.bounded_float(v.get('gain',1.),0,1.5),
                pitch=be.bounded_float(v.get('pitch',0),-12,12),
                lowpass=be.bounded_float(v.get('lowpass',20000),400,20000),
                decay=be.bounded_float(v.get('decay',100),5,100))

def process_sample(x,knobs):
    """Sampler pitch changes duration; filtering and decay are offline/non-destructive."""
    k=safe_knobs(knobs);ratio=2**(k['pitch']/12)
    n=min(be.RATE*be.MAX_SAMPLE_SECONDS,max(1,round(len(x)/ratio)))
    if not len(x):raise ValueError('Empty sample')
    y=np.interp(np.minimum(np.arange(n)*ratio,len(x)-1),np.arange(len(x)),x).astype(np.float32)
    if k['lowpass']<19999 and n>2:
        f=np.fft.rfftfreq(n,1/be.RATE);response=1/np.sqrt(1+(f/k['lowpass'])**4)
        y=np.fft.irfft(np.fft.rfft(y)*response,n=n).astype(np.float32)
    if k['decay']<99.99:
        end=max(1,round(len(y)*k['decay']/100));y=y[:end].copy()
        fade=min(end, max(1,round(.04*be.RATE)), max(1,end//3))
        y[-fade:]*=np.linspace(1,0,fade,dtype=np.float32)
    return be.soft_limit(y)

def write_wav(path,y):
    pcm=(np.clip(y,-.82,.82)*32767).astype('<i2')
    with wave.open(str(path),'wb') as w:
        w.setnchannels(1);w.setsampwidth(2);w.setframerate(be.RATE);w.writeframes(pcm.tobytes())

def render_project(project,loader):
    tracks=[]
    for t in project['tracks']:
        tracks.append((t['id'],loader(t['sample_id']),t['steps'],t['gain']))
    engine=be.BeatEngine();engine.configure(project['bpm'],project['master'],tracks);engine.play()
    frames=round(be.STEPS*be.RATE*60/(project['bpm']*4))
    y=engine.render(frames)
    # Seal one measure exactly; short tail fade avoids a boundary click.
    fade=min(len(y),round(.006*be.RATE))
    if fade:y[-fade:]*=np.linspace(1,0,fade,dtype=np.float32)
    if not len(y) or float(np.max(np.abs(y)))<.0001:raise ValueError('The board is silent. Activate steps or raise the track/lab levels.')
    return y

def original_hit(name):
    """Original procedural nonmusical drum one-shots, generated only on user request."""
    seed=int.from_bytes(hashlib.sha256(('Soundboard original drums v1:'+name).encode()).digest()[:8],'little')
    rng=np.random.default_rng(seed)
    dur={'Kick':.42,'Snare':.32,'Clap':.29,'Closed Hat':.09,'Open Hat':.46,'Tom':.43,'Rim':.10,'Shaker':.23}[name]
    t=np.arange(round(be.RATE*dur))/be.RATE
    noise=rng.normal(0,1,len(t));high=np.diff(noise,prepend=0)
    if name=='Kick':
        freq=46+100*np.exp(-t*38);phase=2*np.pi*np.cumsum(freq)/be.RATE
        y=np.sin(phase)*np.exp(-t*12)+.12*high*np.exp(-t*135)
    elif name=='Snare':
        y=.72*noise*np.exp(-t*18)+.38*np.sin(2*np.pi*180*t)*np.exp(-t*26)
    elif name=='Clap':
        env=sum(np.exp(-np.maximum(0,t-start)*85)*(t>=start) for start in (0,.012,.025))
        y=.55*high*env+.22*noise*np.exp(-t*22)
    elif name in ('Closed Hat','Open Hat'):
        y=high*np.exp(-t*(65 if name=='Closed Hat' else 12))
    elif name=='Tom':
        freq=88+140*np.exp(-t*18);y=np.sin(2*np.pi*np.cumsum(freq)/be.RATE)*np.exp(-t*10)+.12*noise*np.exp(-t*55)
    elif name=='Rim':
        y=(np.sin(2*np.pi*1800*t)+.5*np.sin(2*np.pi*3200*t))*np.exp(-t*90)+.15*high*np.exp(-t*120)
    else:y=high*np.exp(-t*19)*np.square(.65+.35*np.sin(2*np.pi*15*t))
    fade=min(120,len(y));y[:fade]*=np.linspace(0,1,fade);y[-fade:]*=np.linspace(1,0,fade)
    peak=max(1e-8,float(np.max(np.abs(y))))
    return (y*.36/peak).astype(np.float32)

class PerformanceLibrary:
    def __init__(self,beat_library):
        self.beat=beat_library;self.root=beat_library.root/'performance';self.root.mkdir(exist_ok=True)
        self.bounces=self.root/'bounces';self.bounces.mkdir(exist_ok=True)
        self.boards=self.root/'boards';self.boards.mkdir(exist_ok=True)
        self.draft=self.root/'draft.json'
    @staticmethod
    def empty_slots():return [None]*SLOTS
    @staticmethod
    def sample_slot(sample):
        return dict(kind='sample',label=sample['label'],sample_id=sample['id'],bounce_id=None,project=None,dirty=False,knobs=safe_knobs())
    @staticmethod
    def blank_project():
        return dict(schema=1,bpm=120,master=.35,tracks=[])
    def validate_slots(self,slots):
        if not isinstance(slots,list) or len(slots)!=SLOTS:raise ValueError('Performance board must contain 64 slots')
        out=[]
        for slot in slots:
            if slot is None:out.append(None);continue
            if not isinstance(slot,dict) or slot.get('kind') not in ('sample','nested'):raise ValueError('Invalid pad slot')
            label=str(slot.get('label','')).strip()[:80] or 'Sample'
            sample=slot.get('sample_id');bounce=slot.get('bounce_id')
            if sample is not None and not be.SAMPLE_ID.fullmatch(str(sample)):raise ValueError('Invalid sample reference')
            if bounce is not None and not BOUNCE_ID.fullmatch(str(bounce)):raise ValueError('Invalid bounce reference')
            # Preserve snapshots even when the user temporarily moves a sample.
            project=slot.get('project')
            if project is not None:
                if not isinstance(project,dict) or project.get('schema')!=1 or not isinstance(project.get('tracks'),list) or len(project['tracks'])>be.MAX_TRACKS:raise ValueError('Invalid nested board')
                # Pattern validation on open/seal also checks available sample files.
                if len(json.dumps(project))>100000:raise ValueError('Nested board too large')
            out.append(dict(kind=slot['kind'],label=label,sample_id=sample,bounce_id=bounce,project=project,dirty=bool(slot.get('dirty',False)),knobs=safe_knobs(slot.get('knobs'))))
        return out
    def board_data(self,slots,master,name=None):
        if name is not None:self.board_path(name)
        return dict(schema=1,slots=self.validate_slots(slots),master=be.bounded_float(master,0,1.5),active_board=name)
    def board_path(self,name):
        if not isinstance(name,str) or not be.PATTERN_NAME.fullmatch(name.strip()):raise ValueError('Use a short name containing letters, numbers, spaces, - or _.')
        return self.boards/(name.strip()+'.json')
    def save_board(self,name,slots,master):
        path=self.board_path(name);self.beat.atomic_json(path,self.board_data(slots,master,name));return path
    def load(self,path):
        if not path.is_file() or path.stat().st_size>1_500_000:raise ValueError('Performance board missing or too large')
        d=json.loads(path.read_text(encoding='utf8'))
        if d.get('schema')!=1:raise ValueError('Unsupported performance board')
        return self.board_data(d['slots'],d['master'],d.get('active_board'))
    def load_board(self,name):return self.load(self.board_path(name))
    def save_draft(self,slots,master,name=None):self.beat.atomic_json(self.draft,self.board_data(slots,master,name))
    def load_draft(self):return self.load(self.draft) if self.draft.exists() else None
    def list_boards(self):return sorted(p.stem for p in self.boards.glob('*.json') if be.PATTERN_NAME.fullmatch(p.stem))
    def source_path(self,slot):
        if slot.get('bounce_id'):
            ident=slot['bounce_id']
            if not BOUNCE_ID.fullmatch(ident):raise ValueError('Invalid bounce ID')
            return self.bounces/(ident+'.wav')
        ident=slot.get('sample_id','')
        if not be.SAMPLE_ID.fullmatch(ident or ''):raise ValueError('Pad has no rendered sample; seal the nested board first')
        return self.beat.samples/(ident+'.wav')
    def new_nested(self,slot=None):
        if slot and slot.get('project'):return self.beat.validate_pattern(slot['project'])
        p=self.blank_project()
        if slot and slot.get('sample_id'):
            track=self.beat.new_track(slot['sample_id']);track['steps'][0]=True;p['tracks']=[track]
        return p
    def seal(self,slot,project,loader):
        project=self.beat.validate_pattern(project)
        y=render_project(project,lambda ident:loader(self.beat.samples/(ident+'.wav')))
        ident='bounce_'+uuid.uuid4().hex
        write_wav(self.bounces/(ident+'.wav'),y)
        prior=slot or {}
        return dict(kind='nested',label=prior.get('label') or 'Nested sample',sample_id=prior.get('sample_id'),bounce_id=ident,project=project,dirty=False,knobs=safe_knobs(prior.get('knobs')))
    def load_original_kit(self):
        rows=self.beat.list_samples();by_id={r['id']:r for r in rows};result=[]
        for name in KIT_NAMES:
            ident='local_'+hashlib.sha256(('Soundboard original drums v1:'+name).encode()).hexdigest()[:32]
            path=self.beat.samples/(ident+'.wav')
            if ident not in by_id:
                if not path.exists():write_wav(path,original_hit(name))
                row=dict(id=ident,label=name,category='original drum',seconds=round(len(original_hit(name))/be.RATE,2),source='procedural')
                rows.append(row);by_id[ident]=row
            result.append(by_id[ident])
        self.beat.atomic_json(self.beat.catalog,rows)
        return result
