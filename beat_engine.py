"""Frame-clocked local step sequencer. Contains no packaged audio or music."""
import json,math,queue,re,uuid
from pathlib import Path
import numpy as np

RATE=48000
STEPS=16
MAX_TRACKS=8
MAX_SAMPLE_SECONDS=15
MIN_BPM=40
MAX_BPM=240
SAMPLE_ID=re.compile(r'local_[a-f0-9]{32}\Z')
TRACK_ID=re.compile(r'[a-f0-9]{32}\Z')
PATTERN_NAME=re.compile(r'[A-Za-z0-9][A-Za-z0-9 _-]{0,39}\Z')

def bounded_float(value,lo,hi):
    value=float(value)
    if not math.isfinite(value):raise ValueError('Invalid numeric value')
    return min(hi,max(lo,value))

def soft_limit(x):
    a=np.abs(x)
    return np.where(a>.65,np.sign(x)*(.65+.17*np.tanh((a-.65)/.17)),x).astype(np.float32)

class BeatEngine:
    """Rendered by the deck's sole output callback, once per block."""
    def __init__(self):
        self.config=(120,.35,())
        self.commands=queue.SimpleQueue()
        self.active=False;self.send_to_cable=False
        self.frame=0;self.next_step_frame=0.;self.step=0;self.playhead=-1
        self.voices={};self.level=0.;self.performance_voices={};self.performance_active=frozenset();self.performance_master=.65
    def configure(self,bpm,master,tracks):
        # Immutable snapshot; callback reads it once for each block.
        bpm=int(bounded_float(bpm,MIN_BPM,MAX_BPM));master=bounded_float(master,0,1.5)
        safe=[]
        for ident,sample,steps,gain in tracks[:MAX_TRACKS]:
            if len(steps)!=STEPS or sample.ndim!=1 or not len(sample) or len(sample)>RATE*MAX_SAMPLE_SECONDS:continue
            safe.append((str(ident),sample,tuple(bool(v) for v in steps),bounded_float(gain,0,1.5)))
        self.config=(bpm,master,tuple(safe))
    def play(self):self.commands.put('play')
    def stop(self):self.commands.put('stop')
    def audition(self,track_id):self.commands.put(('audition',track_id))
    def performance_play(self,slot,sample,gain):
        if len(sample) and len(sample)<=RATE*MAX_SAMPLE_SECONDS:self.commands.put(('performance',int(slot),sample,bounded_float(gain,0,1.5)))
    def stop_performance(self):self.commands.put('performance_stop')
    def set_performance_master(self,value):self.performance_master=bounded_float(value,0,1.5)
    def force_stop(self):
        # Used only after output stream closes or before it opens.
        self.commands=queue.SimpleQueue()
        self.active=False;self.send_to_cable=False;self.voices={};self.performance_voices={};self.performance_active=frozenset()
        self.frame=0;self.next_step_frame=0.;self.step=0;self.playhead=-1;self.level=0.
    def set_send(self,enabled):self.send_to_cable=bool(enabled)
    def _mix_segment(self,out,pos,end,gains):
        length=end-pos
        for ident,(sample,offset) in list(self.voices.items()):
            if ident not in gains:
                self.voices.pop(ident,None);continue
            n=min(length,len(sample)-offset)
            if n>0:out[pos:pos+n]+=sample[offset:offset+n]*gains[ident]
            offset+=n
            if offset>=len(sample):self.voices.pop(ident,None)
            else:self.voices[ident]=(sample,offset)
    def render(self,frames):
        bpm,master,tracks=self.config
        gains={ident:gain for ident,_,_,gain in tracks}
        samples={ident:sample for ident,sample,_,_ in tracks}
        while True:
            try:cmd=self.commands.get_nowait()
            except queue.Empty:break
            if cmd=='play':
                self.active=True;self.frame=0;self.next_step_frame=0.;self.step=0;self.playhead=-1;self.voices={}
            elif cmd=='stop':
                self.active=False;self.voices={};self.playhead=-1
            elif cmd=='performance_stop':self.performance_voices={}
            elif isinstance(cmd,tuple) and cmd[0]=='performance':
                slot,sample,gain=cmd[1:]
                self.performance_voices.pop(slot,None)
                if len(self.performance_voices)>=16:self.performance_voices.pop(next(iter(self.performance_voices)))
                self.performance_voices[slot]=(sample,0,gain)
            elif isinstance(cmd,tuple) and cmd[0]=='audition' and cmd[1] in samples:
                ident=cmd[1];self.voices[ident]=(samples[ident],0)
        out=np.zeros(frames,np.float32)
        if not self.active:
            if self.voices:self._mix_segment(out,0,frames,gains)
        else:
            pos=0
            while pos<frames:
                due=round(self.next_step_frame)-self.frame
                if due<=pos:
                    for ident,sample,steps,gain in tracks:
                        if steps[self.step] and gain>0:
                            # Retrigger one voice per track, bounded polyphony.
                            self.voices[ident]=(sample,0)
                    self.playhead=self.step
                    self.step=(self.step+1)%STEPS
                    self.next_step_frame+=RATE*60./(bpm*4.)
                    continue
                end=min(frames,due)
                self._mix_segment(out,pos,end,gains)
                pos=end
            self.frame+=frames
        out*=master
        if self.performance_voices:
            perf=np.zeros(frames,np.float32)
            for slot,(sample,offset,gain) in list(self.performance_voices.items()):
                n=min(frames,len(sample)-offset)
                if n>0:perf[:n]+=sample[offset:offset+n]*gain
                offset+=n
                if offset>=len(sample):self.performance_voices.pop(slot,None)
                else:self.performance_voices[slot]=(sample,offset,gain)
            out+=perf*self.performance_master
        self.performance_active=frozenset(self.performance_voices)
        out=soft_limit(out)
        self.level=float(np.max(np.abs(out))) if frames else 0.
        return out

class BeatLibrary:
    def __init__(self,root):
        self.root=Path(root)/'beat_lab';self.root.mkdir(parents=True,exist_ok=True)
        self.samples=self.root/'samples';self.samples.mkdir(exist_ok=True)
        self.patterns=self.root/'patterns';self.patterns.mkdir(exist_ok=True)
        self.catalog=self.root/'samples.json';self.draft=self.root/'draft.json'
    @staticmethod
    def atomic_json(path,value):
        temp=path.with_suffix('.new');temp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf8');temp.replace(path)
    def list_samples(self):
        if not self.catalog.exists():return []
        data=json.loads(self.catalog.read_text(encoding='utf8'))
        if not isinstance(data,list):raise ValueError('Invalid Beat Lab sample catalog')
        return [r for r in data if isinstance(r,dict) and SAMPLE_ID.fullmatch(str(r.get('id',''))) and (self.samples/(r['id']+'.wav')).is_file()]
    def add_sample(self,path,start,end,importer):
        if not 0<=start<end or end-start>MAX_SAMPLE_SECONDS:raise ValueError('Beat samples must be 15 seconds or shorter')
        rows=self.list_samples()
        row=importer(path,start,end,dest_dir=self.samples,max_seconds=MAX_SAMPLE_SECONDS)
        if not SAMPLE_ID.fullmatch(row['id']):raise ValueError('Unexpected sample ID')
        rows.append(row);self.atomic_json(self.catalog,rows)
        return row
    def rename_sample(self,ident,new_name):
        name=str(new_name).strip()[:80]
        if not name:raise ValueError('Name cannot be empty')
        rows=self.list_samples()
        row=next((r for r in rows if r['id']==ident),None)
        if row is None:raise ValueError('Sample not found')
        row['label']=name;self.atomic_json(self.catalog,rows);return row
    @staticmethod
    def new_track(sample_id):
        if not SAMPLE_ID.fullmatch(sample_id):raise ValueError('Invalid sample ID')
        return dict(id=uuid.uuid4().hex,sample_id=sample_id,gain=.70,steps=[False]*STEPS)
    def validate_pattern(self,data):
        if not isinstance(data,dict) or data.get('schema')!=1:raise ValueError('Unsupported pattern')
        bpm=int(bounded_float(data['bpm'],MIN_BPM,MAX_BPM));master=bounded_float(data['master'],0,1.5)
        tracks=data.get('tracks')
        if not isinstance(tracks,list) or len(tracks)>MAX_TRACKS:raise ValueError('Invalid track count')
        available={r['id'] for r in self.list_samples()}
        ids=set();out=[]
        for r in tracks:
            ident=r.get('id');sample_id=r.get('sample_id');steps=r.get('steps')
            if not isinstance(ident,str) or not TRACK_ID.fullmatch(ident) or ident in ids:raise ValueError('Invalid track ID')
            if sample_id not in available:raise ValueError('Pattern sample is missing from the library')
            if not isinstance(steps,list) or len(steps)!=STEPS or not all(isinstance(v,bool) for v in steps):raise ValueError('Invalid steps')
            ids.add(ident);out.append(dict(id=ident,sample_id=sample_id,gain=bounded_float(r['gain'],0,1.5),steps=list(steps)))
        return dict(schema=1,bpm=bpm,master=master,tracks=out)
    def pattern_path(self,name):
        if not isinstance(name,str) or not PATTERN_NAME.fullmatch(name.strip()):raise ValueError('Use a short pattern name with letters, numbers, spaces, - or _.')
        return self.patterns/(name.strip()+'.json')
    def save_pattern(self,name,bpm,master,tracks):
        data=self.validate_pattern(dict(schema=1,bpm=bpm,master=master,tracks=tracks));path=self.pattern_path(name)
        self.atomic_json(path,data);return path
    def load_pattern(self,name):
        path=self.pattern_path(name)
        if not path.is_file() or path.stat().st_size>100000:raise ValueError('Pattern not found or too large')
        return self.validate_pattern(json.loads(path.read_text(encoding='utf8')))
    def list_patterns(self):
        return sorted(p.stem for p in self.patterns.glob('*.json') if PATTERN_NAME.fullmatch(p.stem))
    def save_draft(self,bpm,master,tracks,name=None):
        data=self.validate_pattern(dict(schema=1,bpm=bpm,master=master,tracks=tracks))
        if name is not None:self.pattern_path(name)
        data['active_board']=name
        self.atomic_json(self.draft,data)
    def load_draft(self):
        if not self.draft.exists():return None,None
        if self.draft.stat().st_size>100000:raise ValueError('Draft too large')
        data=json.loads(self.draft.read_text(encoding='utf8'))
        name=data.get('active_board')
        if name is not None:self.pattern_path(name)
        return self.validate_pattern(data),name
