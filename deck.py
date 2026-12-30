import os, sys, json, wave, queue, shutil, uuid, subprocess, math, threading, webbrowser, time, re, textwrap
import shared, updater, hotkeys, beat_engine, beat_lab, performance_lab
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, simpledialog, messagebox
import numpy as np
import sounddevice as sd

BUNDLE = Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))
ROOT = Path(os.environ.get('SOUNDBOARD_DATA', str(Path(os.environ.get('LOCALAPPDATA',str(Path.home())))/'Soundboard')))
ROOT.mkdir(parents=True,exist_ok=True)
CLIPS = ROOT/'clips'
CLIPS.mkdir(exist_ok=True)
CATALOG = ROOT/'catalog.json'
RATE = 48000
BLOCK = 960
KEYS = '1234567890qwertyuiopasdfghjklzxcvbnm'
EFFECTS=('Clean','Masked Hero','Demon','High Pitch','Deep Voice','Podium','UWU','E-girl','Goth Mommy Milkers')
# Ratio, highpass Hz, resonant band Hz, band gain dB, lowpass Hz,
# compression threshold, ratio, soft drive, peak cap.
CHARACTER_PROFILES={
    'UWU':(1.30,140,3400,3.3,8500,.105,2.8,1.35,.78),
    'E-girl':(1.16,95,2400,1.9,10500,.15,1.8,1.15,.80),
    'Goth Mommy Milkers':(.88,68,195,3.1,6500,.13,2.3,1.42,.82),
}
COLORS = ['#3ce7db','#ff9b46','#bde94d','#b793ff','#ffdf66','#62dfa5','#ff69c6','#6aafff']
BANK_SIZE=64
PAD_COLUMNS=8
def normalize_keybind(value):
    if value is None or not str(value).strip():return None
    parts=[p.strip().upper() for p in str(value).split('+')]
    aliases={'CONTROL':'CTRL','CMD':'CTRL'}
    mods=[aliases.get(m,m) for m in parts[:-1]]
    if any(m not in ('CTRL','ALT','SHIFT') for m in mods) or len(set(mods))!=len(mods):
        raise ValueError('Use Ctrl, Alt, or Shift plus a letter, number, or F1–F12.')
    key=parts[-1]
    if not re.fullmatch(r'[A-Z0-9]|F(?:[1-9]|1[0-2])',key):
        raise ValueError('Choose a letter, number, or F1–F12. Escape is reserved for stopping pads.')
    return '+'.join([m.title() for m in ('CTRL','ALT','SHIFT') if m in mods]+[key])

def valid_keybind(row):
    try:return normalize_keybind(row.get('keybind'))
    except ValueError:return None

def migrate_keybinds(rows):
    # Assign the old visible index shortcuts exactly once; existing assignments
    # (including explicit None/unbound) never move after reordering or deletion.
    used={valid_keybind(r) for r in rows if 'keybind' in r}
    changed=False
    for i,row in enumerate(rows):
        if 'keybind' in row:continue
        preferred=KEYS[i].upper() if i<len(KEYS) else None
        if preferred is not None and preferred in used:
            preferred=next((k.upper() for k in KEYS if k.upper() not in used),None)
        row['keybind']=preferred;used.add(preferred);changed=True
    return changed

def event_keybind(event):
    key=str(getattr(event,'keysym','')).upper()
    # On Windows Tk keycode is a virtual-key value; this recovers Shift+1 etc.
    code=getattr(event,'keycode',0)
    if 48<=code<=57 or 65<=code<=90:key=chr(code)
    elif 112<=code<=123:key=f'F{code-111}'
    state=int(getattr(event,'state',0))
    mods=[]
    if state & 0x4:mods.append('Ctrl')
    if state & (0x8|0x20000):mods.append('Alt')
    if state & 0x1:mods.append('Shift')
    try:return normalize_keybind('+'.join(mods+[key]))
    except ValueError:return None

def compact_keybind(value):
    if not value:return 'UNBOUND'
    if len(value)<=10:return value
    return value.replace('Ctrl+','C+').replace('Alt+','A+').replace('Shift+','S+')

def pad_color(row):
    name=row['label'].lower();category=row['category'].lower()
    if 'slip' in name or any(w in name for w in ('impact','bonk','thud','fall','crash')):return '#ffdf66'
    if any(w in name for w in ('fart','diarrhea','diarrhoea','toot','poop','shit','plumbing','sputter')) or category=='toilet':return '#ff69c6'
    if category=='sci-fi':return '#a98cff'
    if category=='cartoon':return '#40e3c0'
    if category=='nature':return '#59c6ff'
    if category=='reactions':return '#ffdf66'
    return COLORS[sum(map(ord,row['id']))%len(COLORS)]
def shade(hexcolor,amount):
    rgb=[int(hexcolor[i:i+2],16) for i in (1,3,5)]
    return '#'+''.join(f'{max(0,min(255,int(x*amount))):02x}' for x in rgb)
BG = '#0a0a10'
PANEL = '#15151e'
TEXT = '#f4f0f5'
MUTED = '#9694a8'

# Only the 26 historically generated, bundled starter IDs are retired.
# Personal imports are always local_* and are preserved, even if audio matches.
LEGACY_STARTER_IDS=frozenset('shared_'+h for h in (
    "0625e95b86001216b3a517f4728d91b71b8ee37c65f27c39ac1ce242a830da06",
    "07244eb93d6e1f8f2b320125d52625771deabe4ac739cb87501ebf8a498ea061",
    "0e54005cd0d3f837172a6783434e23f2121be55092558373ae21fe49d57e33f2",
    "133f448e7afc6107697de70f38cb01cafa6e7431d690ab19d2e7b0d1a7e8fd56",
    "1b14d824e4ad1cdc754c07a9e31b62a343496fc99b5df2cf2ce1ffe6f94ead9c",
    "2a28cf86b4ee4bf1ba0c4afedbf9b7c7784a6f1c28387a0ae06e8e8c1bbad6de",
    "2cc3ffe4ca9b21a96efb135a58f9e9eb20a901190bdb8f4f4bb7b6632f92ec2d",
    "3e0ad3dd33816316127147f3281bae415384d17f17f703bef2812557a34d2a03",
    "4026143d3c728324020eb710ddd84c7bb058dac7cb80ae4ee12d04e9f4bc1c48",
    "45a1d3846b7e55ec8b23a54f4a9d181e587b390f2d9dcd5439b82cfab33c4d25",
    "4c5175fb2ac6fe3c33b9f541f111647a8575c848cf95054281a55ca9740b8698",
    "5477c15543bd38acafdf509c289808f6f23f96026bb34f8ba9a5f4e839939d95",
    "68d09fec66f58caac951eb69975e179a3f6c3c9a0386ed337a9ea09efe972aab",
    "6a8e597388c71b3fac0f1e987e8599489230f63d0c1d483d1c8b24da6ac2d9cb",
    "6c6bf573e2640ce1dfbd4936e839a39fa0a74877428c8cd2ed77c49fb566c6a9",
    "77d6124df492e7942bc9cce8e17b495329834996093c3445d0c6198b618523bb",
    "806fd84bbfbbe0f8998cbce765310e6cbec3eb12a1c1fb086d004eb8c146adaa",
    "86aa7bba6c7995b5f5b4d646aa7bd0c770c6fe823250be271952b20181f0e677",
    "8ef4bdf2c7e9996c0355fb8d2344a367bf2f7f1d680b599dc4e74f6fd08c3199",
    "97e5a4fbad0219e65cb55dc40392bd5032d94688db109928c992f241613d2260",
    "97fd30041e8a5b817938da68853ba6316b1a9720c12e4d44092f09279997715e",
    "a91c2eeac5b4f3305e358b9474f3bf5bffe62ff4050d6b02579da75eaa45d2fb",
    "b6ef90d1bdbb22e4f1c0f8505f4085ecd8cb4a0812ced8f8db3ec906536e7aa2",
    "c3d39ef990a29549b3d9622297928c61742ddd58a7249db1f609c8afcba6e65e",
    "ce0d7f09209b2c7f5f4582cedc30f0437faedb5e540bd30d26f4d2bb0a0d8e3e",
    "ce1cf7f62fbce9c0710cee0d8ea21e435a46f3a3d030d7ff423ec9ae611e938c",
))
def load_catalog():
    if not CATALOG.exists():
        save_catalog([])
        return []
    original=json.loads(CATALOG.read_text(encoding='utf-8-sig'))
    retired=[x for x in original if x.get('id') in LEGACY_STARTER_IDS]
    if retired:
        # Back up the exact original catalog once before retiring its generated entries.
        # Do not delete WAV files; retired entries remain tombstoned on disk.
        backup=ROOT/'catalog.before-starter-retirement.json'
        if not backup.exists():shutil.copy2(CATALOG,backup)
        rows=[x for x in original if x.get('id') not in LEGACY_STARTER_IDS]
    else:rows=original
    visible=[x for x in rows if (CLIPS/(x['id']+'.wav')).exists()]
    changed=migrate_keybinds(visible)
    if retired or changed:save_catalog(rows)
    return visible

def save_catalog(rows):
    tmp = CATALOG.with_suffix('.new')
    tmp.write_text(json.dumps(rows,indent=2,ensure_ascii=False),encoding='utf-8')
    tmp.replace(CATALOG)

def audio_stats(x):
    if not len(x):return 0.,0.
    return float(np.max(np.abs(x))),float(np.sqrt(np.mean(np.square(x,dtype=np.float64))))

def db(value):
    return 20*math.log10(max(1e-9,float(value)))

def load_clip(path,start=0.,end=None):
    with wave.open(str(path),'rb') as f:
        if f.getsampwidth()!=2:raise ValueError('PCM 16-bit required')
        sr=f.getframerate();ch=f.getnchannels();total=f.getnframes()
        if not 8000<=sr<=192000 or not 1<=ch<=16:raise ValueError('Unsupported WAV sample rate/channel count')
        lo=min(total,round(start*sr));hi=min(total,round(end*sr)) if end is not None else min(total,lo+180*sr)
        f.setpos(lo)
        x=np.frombuffer(f.readframes(max(0,hi-lo)),dtype='<i2').astype(np.float32).reshape(-1,ch)/32768.
    if len(x)==0:return np.zeros(0,np.float32)
    if ch>1:
        average=x.mean(axis=1)
        rms=np.sqrt(np.mean(np.square(x,dtype=np.float64),axis=0))
        strongest=int(np.argmax(rms));mixed_rms=float(np.sqrt(np.mean(np.square(average,dtype=np.float64))))
        # Stereo in opposite phase can completely cancel in a mono virtual microphone.
        # Fall back to the strongest channel when averaging loses more than 6 dB.
        x=x[:,strongest].copy() if mixed_rms < .5*float(rms[strongest]) else average
    else:x=x[:,0].copy()
    if sr!=RATE:
        x=np.interp(np.arange(round(len(x)*RATE/sr))*sr/RATE,np.arange(len(x)),x).astype(np.float32)
    return x

def find_ffmpeg():
    ff=shutil.which('ffmpeg')
    if ff:return ff
    win=Path(os.environ.get('LOCALAPPDATA',''))/'Microsoft'/'WinGet'
    link=win/'Links'/'ffmpeg.exe'
    if link.is_file():return str(link)
    return next((str(p) for p in (win/'Packages').glob('Gyan.FFmpeg_*/ffmpeg*/bin/ffmpeg.exe') if p.is_file()),None)

def import_clip(path,start=0.,end=180.,dest_dir=None,max_seconds=180):
    start=float(start);end=float(end)
    if not 0<=start<end or end-start>max_seconds:raise ValueError(f'Trim range must be positive and no longer than {max_seconds} seconds')
    ident='local_'+uuid.uuid4().hex;out=(Path(dest_dir) if dest_dir is not None else CLIPS)/(ident+'.wav')
    ff=find_ffmpeg()
    try:
        samples=None
        if Path(path).suffix.lower()=='.wav':
            try:samples=load_clip(Path(path),start,end)
            except (wave.Error,ValueError):pass
        if samples is None:
            if not ff:raise ValueError('FFmpeg not found. Run Setup or import PCM16 WAV.')
            # Decode stereo rather than pre-mixing to mono, then fold safely.
            cmd=[ff,'-nostdin','-hide_banner','-loglevel','error','-ss',str(start),'-protocol_whitelist','file,pipe','-i',str(path),'-t',str(end-start),'-vn','-ac','2','-ar',str(RATE),'-c:a','pcm_s16le',str(out)]
            proc=subprocess.run(cmd,check=True,timeout=90,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),capture_output=True)
            samples=load_clip(out)
        samples=samples[:round(max_seconds*RATE)]
        if not len(samples):raise ValueError('Trim contains no audio; choose a range within the source duration.')
        peak,rms=audio_stats(samples)
        if peak<.00015 or rms<.00002:raise ValueError('The selected audio is silent; use a different source or trim.')
        # Moderate normalization of quiet pads, never exceed a safe peak or boost >8x.
        gain=min(8.,.10/max(rms,1e-9),.42/max(peak,1e-9))
        pcm=np.asarray(np.clip(samples*gain,-.42,.42)*32767,dtype='<i2')
        with wave.open(str(out),'wb') as f:
            f.setnchannels(1);f.setsampwidth(2);f.setframerate(RATE);f.writeframes(pcm.tobytes())
        return dict(id=ident,label=Path(path).stem.replace('_',' ')[:80],category='custom',seconds=round(len(samples)/RATE,2))
    except Exception:
        out.unlink(missing_ok=True);raise

class SampleFIFO:
    # Different WASAPI devices can ask for different frame counts.
    # Preserve unused frames across callbacks rather than discarding them.
    def __init__(self,maxsize=12):
        self.q=queue.Queue(maxsize=maxsize);self.tail=np.zeros(0,np.float32)
        self.dropped=0;self.short=0
    def put_nowait(self,x):self.q.put_nowait(x)
    def get_nowait(self):return self.q.get_nowait()
    def feed(self,x):
        try:self.q.put_nowait(x)
        except queue.Full:
            try:self.q.get_nowait();self.dropped+=1
            except queue.Empty:pass
            try:self.q.put_nowait(x)
            except queue.Full:self.dropped+=1
    def read(self,n):
        out=np.zeros(n,np.float32);pos=0
        while pos<n:
            if not len(self.tail):
                try:self.tail=self.q.get_nowait()
                except queue.Empty:break
            k=min(n-pos,len(self.tail));out[pos:pos+k]=self.tail[:k]
            self.tail=self.tail[k:];pos+=k
        if pos<n:self.short+=n-pos
        return out,pos
    def clear(self):
        self.tail=np.zeros(0,np.float32)
        while True:
            try:self.q.get_nowait()
            except queue.Empty:break

class Mixer:
    def __init__(self):
        self.commands=queue.SimpleQueue()
        self.beat=beat_engine.BeatEngine()
        self.micq=SampleFIFO(12)
        self.clip=None;self.pos=0;self.active_id=None
        self.mic_gain=1.25; self.pad_gain=.35; self.master=.95; self.muted=False
        self.effect='Clean'; self.phase=0; self.delay=np.zeros(14400,np.float32);self.delay_pos=0
        self.pitchbuf=np.zeros(8192,np.float32);self.pitchpos=0;self.pitchphase=0.;self.podium_state=np.zeros((3,2),np.float64);self.podium_gain=1.;self.voice_states={name:np.zeros((3,2),np.float64) for name in CHARACTER_PROFILES};self.voice_gains={name:1. for name in CHARACTER_PROFILES};self.level=0.;self.input=None;self.output=None;self.monitor=None;self.live=False;self.error=''
        self.monitor_enabled=True;self.monitorq=SampleFIFO(12);self.monitor_error='';self.pad_level=0.;self.monitor_level=0.;self.last_pad_peak=0.;self.last_monitor_peak=0.;self.pad_frames=0;self.pad_total=0;self.source_peak=0.;self.source_rms=0.;self.last_pad_id=None;self.output_callbacks=0;self.monitor_callbacks=0;self.output_underflows=0;self.monitor_underflows=0;self.mic_overflows=0;self.last_output_at=0.
    def receive(self,indata,frames,time_info,status):
        if getattr(status,'input_overflow',False):self.mic_overflows+=1
        if not self.muted:self.micq.feed(indata[:,0].copy())
    def pitch(self,x,ratio):
        # Two cross-faded interpolated delay heads prevent hard resets.
        n=len(x);w=np.arange(n);base=self.pitchpos+w;size=len(self.pitchbuf)
        self.pitchbuf[base%size]=x
        phase=(self.pitchphase+w*(1-ratio)/2400)%1
        phase2=(phase+.5)%1
        def tap(ph):
            pos=base-100-ph*2400
            lo=np.floor(pos).astype(int)
            f=pos-lo
            return self.pitchbuf[lo%size]*(1-f)+self.pitchbuf[(lo+1)%size]*f
        mix=np.sin(np.pi*phase)**2
        y=tap(phase)*mix+tap(phase2)*(1-mix)
        self.pitchphase=(self.pitchphase+n*(1-ratio)/2400)%1
        self.pitchpos=(self.pitchpos+n)%size
        return y.astype(np.float32)
    def podium_filter(self,x,index,kind,freq,q=.707,gain=0.,state=None):
        w=2*np.pi*freq/RATE;c=np.cos(w);sn=np.sin(w);alpha=sn/(2*q)
        if kind=='highpass':
            b0=(1+c)/2;b1=-(1+c);b2=b0;a0=1+alpha;a1=-2*c;a2=1-alpha
        elif kind=='lowpass':
            b0=(1-c)/2;b1=1-c;b2=b0;a0=1+alpha;a1=-2*c;a2=1-alpha
        else:
            A=10**(gain/40);b0=1+alpha*A;b1=-2*c;b2=1-alpha*A;a0=1+alpha/A;a1=-2*c;a2=1-alpha/A
        state=self.podium_state if state is None else state
        b0,b1,b2,a1,a2=(k/a0 for k in (b0,b1,b2,a1,a2));z1,z2=state[index]
        out=np.empty(len(x),np.float32)
        for i,v in enumerate(x):
            y=b0*v+z1;z1=b1*v-a1*y+z2;z2=b2*v-a2*y;out[i]=y
        state[index]=(z1,z2)
        return out
    def podium(self,x):
        # Generic warm radio/podium baritone. No voice samples, no speaker model.
        y=self.pitch(x,.91)
        y=self.podium_filter(y,0,'highpass',72)
        y=self.podium_filter(y,1,'peak',170,.85,3.)
        y=self.podium_filter(y,2,'lowpass',7200)
        rms=float(np.sqrt(np.mean(y*y))) if len(y) else 0.
        threshold=.12;ratio=2.8
        desired=1. if rms<=threshold else (threshold/rms)**(1-1/ratio)
        # Fast attack, slower release and ramp between blocks to avoid clicks.
        old=self.podium_gain
        self.podium_gain=old+(desired-old)*(.70 if desired<old else .14)
        gains=np.linspace(old,self.podium_gain,len(y),dtype=np.float32)
        return (np.tanh(y*gains*1.2)*.82).astype(np.float32)
    def reset_voice(self):
        self.delay.fill(0);self.delay_pos=0;self.pitchbuf.fill(0);self.pitchpos=0;self.pitchphase=0.
        self.podium_state.fill(0);self.podium_gain=1.
        for name in CHARACTER_PROFILES:self.voice_states[name].fill(0);self.voice_gains[name]=1.
    def set_effect(self,name):
        self.effect=name if name in EFFECTS else 'Clean';self.reset_voice()
    def character_voice(self,x,name):
        # Distinct generic tone shaping, not any speaker's voice clone:
        # lightweight pitch shift and formant-like resonance EQ, smooth dynamics.
        ratio,hp,band,gain,lp,threshold,comp_ratio,drive,cap=CHARACTER_PROFILES[name]
        state=self.voice_states[name]
        y=self.pitch(x,ratio)
        y=self.podium_filter(y,0,'highpass',hp,state=state)
        y=self.podium_filter(y,1,'peak',band,.85,gain,state=state)
        y=self.podium_filter(y,2,'lowpass',lp,state=state)
        rms=float(np.sqrt(np.mean(y*y))) if len(y) else 0.
        desired=1. if rms<=threshold else (threshold/rms)**(1-1/comp_ratio)
        old=self.voice_gains[name];new=old+(desired-old)*(.65 if desired<old else .12)
        self.voice_gains[name]=new
        env=np.linspace(old,new,len(y),dtype=np.float32)
        return (np.tanh(y*env*drive)*cap).astype(np.float32)
    def fx(self,x):
        if self.effect in CHARACTER_PROFILES:return self.character_voice(x,self.effect)
        if self.effect=='Podium':return self.podium(x)
        if self.effect=='Masked Hero':return np.tanh(self.pitch(x,.73)*2)*.53
        if self.effect=='Demon':return np.tanh(self.pitch(x,.58)*3.4)*.48
        if self.effect=='High Pitch':return self.pitch(x,1.38)
        if self.effect=='Deep Voice':return self.pitch(x,.82)
        return x
    def monitor_transmit(self,outdata,frames,time_info,status):
        self.monitor_callbacks+=1
        if getattr(status,'output_underflow',False):self.monitor_underflows+=1
        a,_=self.monitorq.read(frames)
        outdata[:]=a[:,None]
        self.monitor_level=float(np.max(np.abs(a))) if len(a) else 0.
        self.last_monitor_peak=max(self.last_monitor_peak,self.monitor_level)
    def render(self,frames):
        while True:
            try:c=self.commands.get_nowait()
            except queue.Empty:break
            if c[0]=='play':
                self.active_id,self.clip,self.pos=c[1],c[2],0
                self.last_pad_id=c[1];self.pad_frames=0;self.pad_total=len(self.clip)
                self.source_peak,self.source_rms=c[3],c[4]
                self.last_pad_peak=0.;self.last_monitor_peak=0.
            if c[0]=='stop':self.clip=None;self.active_id=None;self.pos=0
        y=np.zeros(frames,dtype=np.float32)
        if self.live and not self.muted:
            x,n=self.micq.read(frames)
            if n:y[:n]=self.fx(x[:n])*self.mic_gain
        elif self.muted:self.micq.clear()
        pad=np.zeros(frames,dtype=np.float32)
        if self.clip is not None:
            n=min(frames,len(self.clip)-self.pos)
            pad[:n]=self.clip[self.pos:self.pos+n]*self.pad_gain
            y+=pad;self.pos+=n;self.pad_frames+=n
            if self.pos>=len(self.clip):self.clip=None;self.active_id=None
        pad_only=np.clip(pad*self.master,-.82,.82)
        self.pad_level=float(np.max(np.abs(pad_only))) if len(pad_only) else 0.
        self.last_pad_peak=max(self.last_pad_peak,self.pad_level)
        beat=self.beat.render(frames)  # one sample-clock render, shared by both buses
        if not self.live or self.beat.send_to_cable:y+=beat
        if self.monitor is not None:
            # HEAR PADS affects pad monitoring only, not the Beat Lab preview.
            local=(pad if self.monitor_enabled else np.zeros(frames,np.float32))+beat
            self.monitorq.feed(beat_engine.soft_limit(local*self.master))
        y=y*self.master
        a=np.abs(y);y=np.where(a>.65,np.sign(y)*(.65+.17*np.tanh((a-.65)/.17)),y).astype(np.float32)
        self.level=float(np.max(np.abs(y))) if len(y) else 0.
        return y
    def transmit(self,outdata,frames,time_info,status):
        self.output_callbacks+=1;self.last_output_at=time.monotonic()
        if getattr(status,'output_underflow',False):self.output_underflows+=1
        try:outdata[:]=self.render(frames)[:,None]
        except Exception as e:
            outdata.fill(0); self.error=str(e)
    def start(self,output,mic=None,monitor=None):
        self.stop()
        self.live=mic is not None
        self.error='';self.monitor_error=''
        try:
            if mic is not None:
                self.input=sd.InputStream(device=mic,channels=1,samplerate=RATE,blocksize=BLOCK,latency='high',dtype='float32',callback=self.receive)
                self.input.start()
            channels=min(2,int(sd.query_devices(output)['max_output_channels']))
            self.output=sd.OutputStream(device=output,channels=channels,samplerate=RATE,blocksize=BLOCK,latency='high',dtype='float32',callback=self.transmit)
            self.output.start()
            if mic is not None and monitor is not None and monitor!=output:
                try:
                    ch=min(2,int(sd.query_devices(monitor)['max_output_channels']))
                    self.monitor=sd.OutputStream(device=monitor,channels=ch,samplerate=RATE,blocksize=BLOCK,latency='high',dtype='float32',callback=self.monitor_transmit)
                    self.monitor.start()
                except Exception as e:
                    self.monitor_error=str(e)
                    if self.monitor is not None:
                        try:self.monitor.close()
                        except Exception:pass
                    self.monitor=None
        except Exception:
            self.stop();raise
    def stop(self):
        for stream in (self.input,self.output,self.monitor):
            if stream is not None:
                try:stream.stop();stream.close()
                except Exception:pass
        self.input=self.output=self.monitor=None;self.live=False
        self.beat.force_stop()
        self.monitorq=SampleFIFO(12)
        self.clip=None;self.active_id=None
        self.commands=queue.SimpleQueue();self.micq=SampleFIFO(12)
        self.reset_voice()
        self.level=0.;self.pad_level=0.;self.monitor_level=0.
        self.output_callbacks=0;self.monitor_callbacks=0;self.output_underflows=0;self.monitor_underflows=0;self.mic_overflows=0;self.last_output_at=0.
    def play(self,ident,x):
        peak,rms=audio_stats(x)
        if not len(x):raise ValueError('This pad contains no audio.')
        self.commands.put(('play',ident,x,peak,rms))
        return peak,rms
    def stop_pads(self):
        self.commands.put(('stop',))

def devices():
    entries=sd.query_devices()
    host=sd.query_hostapis()
    ins={};outs={}
    for i,d in enumerate(entries):
        if host[d['hostapi']]['name']!='Windows WASAPI':continue
        name=d['name']
        if d['max_input_channels'] and 'cable output' not in name.lower():ins[f'{name} [{i}]']=i
        if d['max_output_channels']:outs[f'{name} [{i}]']=i
    if not ins or not outs:
        for i,d in enumerate(entries):
            name=d['name']
            if d['max_input_channels'] and 'cable output' not in name.lower():ins.setdefault(f'{name} [{i}]',i)
            if d['max_output_channels']:outs.setdefault(f'{name} [{i}]',i)
    return ins,outs

def preferred_device(options,direction):
    # Prefer actual Windows WASAPI default, rather than first enumerated monitor/HDMI.
    try:
        host=next(h for h in sd.query_hostapis() if h['name']=='Windows WASAPI')
        idx=host['default_'+direction+'_device']
        for name,value in options.items():
            if idx==value:return name
    except Exception:pass
    try:
        idx=sd.default.device[0 if direction=='input' else 1]
        for name,value in options.items():
            if idx==value:return name
    except Exception:pass
    return next(iter(options),'')

def meter_width(value,width=90):
    # Log-scale visibility for quiet but nonzero audio.
    return width*max(0.,min(1.,(db(value)+60.)/60.))

def local_test_signal():
    n=np.arange(RATE*1.2,dtype=np.float32);t=n/RATE
    fade=np.clip(np.minimum(t,1.2-t)*25,0,1)
    # Low-volume single diagnostic tone, not music and never sent to a live mic.
    return (.16*np.sin(2*np.pi*440*t)*fade).astype(np.float32)

class Board:
    def __init__(self,root):
        self.root=root; self.rows=load_catalog()
        self.buffers={}
        self.mix=Mixer()
        try:
            settings=json.loads((ROOT/'levels.json').read_text())
            for k,limit in [('mic_gain',3),('pad_gain',2),('master',1)]:
                if k in settings:setattr(self.mix,k,min(limit,max(0,float(settings[k]))))
        except Exception:pass
        self.route='off';self.padwidgets={};self.current=None;self.pending_pad=None;self.pending_at=0.;self.flash_until=0.;self.flash_seq=0;self.pad_cols=PAD_COLUMNS;self.pad_bank=0;self.pad_size=86;self.pad_available=(1120,430);self.resize_job=None;self.tick_job=None;self.closed=False;self.active_mic='';self.active_output='';self.active_listen='';self.last_label='none';self.staged_update=None;self.pad_lock=hotkeys.GlobalHotkeys();self.lock_keys={};self.lock_skipped=[]
        root.title('Soundboard');root.geometry('1250x850');root.minsize(820,580);root.configure(bg=BG)
        style=ttk.Style();style.theme_use('clam')
        style.configure('TCombobox',fieldbackground='#20202b',background='#242432',foreground=TEXT,arrowcolor=TEXT,bordercolor='#383847')
        style.map('TCombobox',fieldbackground=[('readonly','#20202b')],foreground=[('readonly',TEXT)],selectbackground=[('readonly','#20202b')],selectforeground=[('readonly',TEXT)])
        try:root.iconbitmap(str(BUNDLE/'assets'/'soundboard.ico'))
        except tk.TclError:pass
        root.option_add('*TCombobox*Listbox.background','#20202b')
        root.option_add('*TCombobox*Listbox.foreground',TEXT)
        self.top=tk.Frame(root,bg=BG);self.top.pack(fill='x',padx=18,pady=(10,6))
        title=tk.Frame(self.top,bg=BG);title.pack(side='left')
        tk.Label(title,text='SOUNDBOARD',font=('Bahnschrift',24,'bold'),fg=TEXT,bg=BG).pack(anchor='w')
        tk.Label(title,text='PERFORMANCE MIXER  /  v1.0.11',font=('Consolas',10),fg='#ff4d6d',bg=BG).pack(anchor='w')
        self.status=tk.Label(self.top,text='●  OFFLINE',font=('Consolas',12,'bold'),bg=BG,fg=MUTED);self.status.pack(side='right',padx=6)
        self.lockbtn=self.button(self.top,'PAD LOCK OFF',self.toggle_pad_lock,'#333344')
        self.lockbtn.pack(side='right',padx=6)
        tk.Label(self.top,text='Ctrl+Alt+F11 unlocks',bg=BG,fg=MUTED,font=('Consolas',9)).pack(side='right',padx=4)
        self.beatstatus=tk.Label(self.top,text='',bg=BG,fg='#40e3c0',font=('Consolas',9,'bold'));self.beatstatus.pack(side='right',padx=4)
        style.configure('TNotebook',background=BG,borderwidth=0)
        style.configure('TNotebook.Tab',background='#232636',foreground=MUTED,padding=(18,5),font=('Consolas',10,'bold'))
        style.map('TNotebook.Tab',background=[('selected','#3a4055')],foreground=[('selected',TEXT)])
        self.tabs=ttk.Notebook(root);self.tabs.pack(fill='both',expand=True,padx=12,pady=(0,8))
        self.padpage=tk.Frame(self.tabs,bg=BG);self.beatpage=tk.Frame(self.tabs,bg=BG)
        self.tabs.add(self.padpage,text='SOUNDBOARD');self.tabs.add(self.beatpage,text='BEAT LAB')
        bar=tk.Frame(self.padpage,bg=PANEL,padx=10,pady=6);bar.pack(fill='x',padx=12,pady=(4,5))
        self.micvar=tk.StringVar();self.outvar=tk.StringVar()
        for col in (1,3):bar.columnconfigure(col,weight=1)
        self.text(bar,'MIC INPUT',MUTED).grid(row=0,column=0,sticky='w',padx=(0,8))
        self.micbox=ttk.Combobox(bar,textvariable=self.micvar,state='readonly',width=25);self.micbox.grid(row=0,column=1,sticky='ew')
        self.text(bar,'LISTEN OUT',MUTED).grid(row=0,column=2,padx=(14,8))
        self.outbox=ttk.Combobox(bar,textvariable=self.outvar,state='readonly',width=25);self.outbox.grid(row=0,column=3,sticky='ew')
        self.button(bar,'↻',self.refresh).grid(row=0,column=4,padx=(8,0))
        route_controls=tk.Frame(bar,bg=PANEL);route_controls.grid(row=1,column=0,columnspan=5,sticky='ew',pady=(5,0))
        for label,action,color in [('PREVIEW',self.preview,'#34586b'),('START LIVE MIC',self.live,'#286958'),('DISCONNECT',self.disconnect,'#753243'),('LOCAL TEST',self.local_test,'#34586b'),('AUDIO CHECK',self.diagnostics,'#34586b')]:
            self.button(route_controls,label,action,color).pack(side='left',fill='x',expand=True,padx=2)
        self.refresh()
        self.micbox.bind('<<ComboboxSelected>>',self.device_changed)
        self.micbox.bind('<FocusIn>',lambda _e:self.unlock_for_edit())
        self.outbox.bind('<<ComboboxSelected>>',self.device_changed)
        self.outbox.bind('<FocusIn>',lambda _e:self.unlock_for_edit())
        mixbar=tk.Frame(self.padpage,bg=PANEL,padx=8,pady=4);mixbar.pack(fill='x',padx=12,pady=(0,5))
        for label,prop in [('MIC BOOST %','mic_gain'),('PADS','pad_gain'),('MASTER','master')]:
            frame=tk.Frame(mixbar,bg=PANEL);frame.pack(side='left',fill='x',expand=True,padx=5)
            self.text(frame,label,MUTED).pack(anchor='w')
            s=tk.Scale(frame,from_=0,to=(300 if prop=='mic_gain' else 200 if prop=='pad_gain' else 100),orient='horizontal',showvalue=True,bg=PANEL,fg=TEXT,highlightthickness=0,troughcolor='#333342',activebackground='#ff4d6d',sliderrelief='flat',length=92,width=9,sliderlength=16,command=lambda v,p=prop:setattr(self.mix,p,float(v)/100))
            s.set(round(getattr(self.mix,prop)*100));s.pack(fill='x')
        ef=tk.Frame(mixbar,bg=PANEL);ef.pack(side='left',padx=6)
        self.text(ef,'VOICE FX',MUTED).pack(anchor='w')
        self.effect=tk.StringVar(value='Clean')
        self.effectbox=ttk.Combobox(ef,textvariable=self.effect,state='readonly',width=22,values=EFFECTS);self.effectbox.pack();cb=self.effectbox
        cb.bind('<<ComboboxSelected>>',lambda _:self.mix.set_effect(self.effect.get()))
        cb.bind('<FocusIn>',lambda _e:self.unlock_for_edit())
        self.mutebtn=self.button(ef,'MUTE MIC',self.mute);self.mutebtn.pack(fill='x',pady=(2,0))
        meter=tk.Frame(mixbar,bg=PANEL);meter.pack(side='right',padx=5)
        self.meters={}
        for label,prop,color in [('OUTPUT','level','#40cba8'),('PAD','pad_level','#ffdf66'),('MONITOR','monitor_level','#59a6ff')]:
            self.text(meter,label,MUTED).pack(anchor='w')
            cv=tk.Canvas(meter,width=74,height=7,bg='#262632',highlightthickness=0);cv.pack()
            fill=cv.create_rectangle(0,0,0,7,fill=color,outline='')
            self.meters[prop]=(cv,fill)
        tools=tk.Frame(self.padpage,bg=BG);tools.pack(fill='x',padx=12,pady=(0,3))
        self.count=self.text(tools,'',MUTED);self.count.pack(side='left',padx=2)
        self.button(tools,'+ ADD AUDIO',self.add,'#26475b').pack(side='right',padx=4)
        self.update_btn=self.button(tools,'UPDATE',self.update_shared,'#26475b')
        self.update_btn.pack(side='right',padx=4)
        self.button(tools,'STOP ALL PADS',self.stop_pads,'#733045').pack(side='right',padx=4)
        self.hear=tk.BooleanVar(value=True)
        tk.Checkbutton(tools,text='HEAR PADS',variable=self.hear,command=lambda:setattr(self.mix,'monitor_enabled',self.hear.get()),font=('Consolas',10),bg=BG,fg='#40cba8',activebackground=BG,activeforeground=TEXT,selectcolor=PANEL).pack(side='right',padx=4)
        self.pin=tk.BooleanVar(value=False)
        tk.Checkbutton(tools,text='PIN WINDOW',variable=self.pin,command=lambda:root.attributes('-topmost',self.pin.get()),font=('Consolas',10),bg=BG,fg=MUTED,activebackground=BG,activeforeground=TEXT,selectcolor=PANEL).pack(side='right',padx=4)
        self.hint=self.text(self.padpage,'Click to play / right-click to edit pad or keybind / shortcuts while focused',MUTED);self.hint.pack(anchor='w',padx=13,pady=(0,1))
        self.health=self.text(self.padpage,'Audio idle',MUTED);self.health.pack(anchor='w',padx=13,pady=(0,2))
        self.chassis=tk.Frame(self.padpage,bg='#10111b',highlightthickness=2,highlightbackground='#333746')
        self.chassis.pack(fill='both',expand=True,padx=10,pady=(0,6))
        rail=tk.Frame(self.chassis,bg='#191b28');rail.pack(fill='x',padx=6,pady=(4,0))
        tk.Label(rail,text='PAD MATRIX',bg='#191b28',fg='#a2a9c0',font=('Consolas',9,'bold')).pack(side='left',padx=5)
        self.bankstatus=tk.Label(rail,text='',bg='#191b28',fg='#3ce7db',font=('Consolas',9,'bold'))
        self.bankstatus.pack(side='left',padx=9)
        self.nextbank=self.button(rail,'NEXT  ›',lambda:self.change_bank(1))
        self.nextbank.pack(side='right',padx=2)
        self.prevbank=self.button(rail,'‹  PREV',lambda:self.change_bank(-1))
        self.prevbank.pack(side='right',padx=2)
        self.pad_host=tk.Frame(self.chassis,bg='#090b13')
        self.pad_host.pack(fill='both',expand=True,padx=6,pady=5)
        self.pad_host.pack_propagate(False)
        self.grid=tk.Frame(self.pad_host,bg='#090b13');self.grid.pack(expand=True)
        self.pad_host.bind('<Configure>',self.resize_pads)
        root.bind('<KeyPress>',self.key)
        root.protocol('WM_DELETE_WINDOW',self.close)
        self.draw()
        self.lab=performance_lab.PerformanceLab(self.beatpage,self,ROOT,import_clip,load_clip)
        self.tabs.bind('<<NotebookTabChanged>>',self.tab_changed)
        self.tick()
    def text(self,parent,text,fg=TEXT):
        return tk.Label(parent,text=text,font=('Consolas',9,'bold'),bg=parent.cget('bg'),fg=fg)
    def button(self,parent,text,fn,color='#2a2a38'):
        return tk.Button(parent,text=text,command=fn,bg=color,fg=TEXT,activebackground='#575767',activeforeground=TEXT,font=('Consolas',9,'bold'),relief='flat',borderwidth=0,padx=7,pady=4,cursor='hand2')
    def tab_changed(self,_event=None):
        if self.tabs.select()==str(self.beatpage):self.unlock_for_edit()
        # Never change audio route or restart a beat when switching tabs.
    def toggle_pad_lock(self):
        if self.pad_lock.active or self.lock_keys:
            self.disable_pad_lock();return
        if self.tabs.select()!=str(self.padpage):
            messagebox.showinfo('PAD LOCK','Return to the Soundboard tab to enable pad keys.');return
        if self.update_btn.cget('state')=='disabled':
            messagebox.showinfo('PAD LOCK','Wait until the update check or download finishes.');return
        bindings=[(valid_keybind(r),r['id']) for r in self.rows if valid_keybind(r)]
        if not bindings:
            messagebox.showinfo('PAD LOCK','Assign at least one pad keybind first.');return
        if not messagebox.askyesno('Enable PAD LOCK?', 'Windows routes assigned shortcuts to Soundboard even when another app is focused, where supported. Games using raw input may still see a key. Other keys and controller input are untouched. Do not leave PAD LOCK on while typing. Use Ctrl+Alt+F11 any time to release the keys. Continue?'):
            return
        result=self.pad_lock.start(bindings)
        self.lock_skipped=result['skipped']
        if not result['ok']:
            self.lock_keys={}
            self.lockbtn.config(text='PAD LOCK OFF',bg='#333344')
            messagebox.showwarning('PAD LOCK unavailable',result['error']);return
        self.lock_keys=result['registered']
        self.lockbtn.config(text=f'PAD LOCK ON ({len(self.lock_keys)})',bg='#bd294a')
        skipped='; '.join(f'{k}: {why}' for k,why in self.lock_skipped)
        self.hint.config(text='PAD LOCK ON / Ctrl+Alt+F11 unlocks'+(' / Skipped: '+skipped[:120] if skipped else ''))
    def disable_pad_lock(self,reason='PAD LOCK OFF'):
        if self.pad_lock.stop():
            self.lock_keys={};self.lockbtn.config(text='PAD LOCK OFF',bg='#333344')
            self.hint.config(text=reason+' / keyboard released')
            return True
        self.lockbtn.config(text='RELEASING KEYS',bg='#bd294a')
        self.hint.config(text='PAD LOCK did not release immediately. Close Soundboard to release registered keys.')
        return False
    def unlock_for_edit(self):
        if self.pad_lock.active or self.lock_keys:
            return self.disable_pad_lock('PAD LOCK OFF for editing')
        return True
    def poll_pad_lock(self):
        for kind,value in self.pad_lock.drain():
            if kind=='unlock':
                self.disable_pad_lock('Emergency unlock');return
            if kind=='error':
                self.disable_pad_lock('PAD LOCK error: '+str(value));return
            if kind=='pad' and self.pad_lock.active and self.lock_keys and self.root.grab_current() is None:
                row=next((r for r in self.rows if r['id']==value),None)
                if row:self.hit(row)
        if self.lock_keys and not self.pad_lock.active:
            self.disable_pad_lock('PAD LOCK stopped')
    def refresh(self):
        self.ins,self.outs=devices()
        self.micbox['values']=list(self.ins)
        public=[s for s in self.outs if 'vb-audio virtual cable' not in s.lower() and 'cable input' not in s.lower()]
        self.outbox['values']=public
        if self.micvar.get() not in self.ins:self.micvar.set(preferred_device(self.ins,'input'))
        if self.outvar.get() not in public:self.outvar.set(preferred_device({k:self.outs[k] for k in public},'output'))
        self.cable=next((i for n,i in self.outs.items() if 'cable input' in n.lower()),None)
    def device_changed(self,_event=None):
        if not self.unlock_for_edit():return
        if self.route=='live':self.activate(True)
        elif self.route=='preview':self.activate(False)
    def preview(self):
        self.activate(False)
    def local_test(self):
        if not self.unlock_for_edit():return
        if self.route=='live' and not messagebox.askyesno('Local audio test','This switches to Preview and temporarily disconnects your virtual microphone. The test will only play through LISTEN OUT, never the call. Continue?'):return
        if not self.activate(False):return
        self.last_label='Local test tone'
        self.mix.play('__diagnostic__',local_test_signal())
        self.hint.config(text='LOCAL TEST / listen for the 1.2-second tone. Use START LIVE MIC to return.')
    def diagnostics(self):
        if not self.unlock_for_edit():return
        m=self.mix
        def stream(st):
            return 'active' if st is not None and getattr(st,'active',False) else 'not active'
        info=[
            'Soundboard 1.0.11 — audio check (no audio is recorded or uploaded)',
            f'Route: {self.route} | Mic: {self.active_mic or "none"}',
            f'Active output: {self.active_output or "none"}',
            f'Listening output: {self.active_listen or "none"}',
            f'Output stream: {stream(m.output)} | Monitor: {stream(m.monitor)} | Hear pads: {m.monitor_enabled}',
            f'PADS {m.pad_gain*100:.0f}% | MASTER {m.master*100:.0f}% | MIC {m.mic_gain*100:.0f}% | Muted mic: {m.muted}',
            f'Last pad: {self.last_label} | rendered {m.pad_frames/RATE:.3f}/{m.pad_total/RATE:.3f} sec',
            f'Source peak {db(m.source_peak):.1f} dBFS | RMS {db(m.source_rms):.1f} dBFS',
            f'Pad mix peak {db(m.last_pad_peak):.1f} dBFS | Monitor peak {db(m.last_monitor_peak):.1f} dBFS',
            f'Output callbacks {m.output_callbacks} | hardware underflows {m.output_underflows}',
            f'Monitor callbacks {m.monitor_callbacks} | hardware underflows {m.monitor_underflows}',
            f'Monitor FIFO dropped blocks {m.monitorq.dropped} | short samples {m.monitorq.short}',
            f'Mic FIFO dropped blocks {m.micq.dropped} | hardware overflows {m.mic_overflows}',
            f'Last error: {m.error or m.monitor_error or "none"}',
            'Global pad lock: OFF (released before opening this check)',
            'Last skipped keys: '+('; '.join(f'{k}: {why}' for k,why in self.lock_skipped) or 'none'),
            '',
            'Try PREVIEW or LOCAL TEST to isolate the physical listening device.',
            'PAD meter should move during a sound even when mic is muted.',
            'If PAD moves but sound is missing locally, check LISTEN OUT and MONITOR.',
            'If PAD moves and preview works but call is silent, inspect the app input and noise filters.'
        ]
        window=tk.Toplevel(self.root);window.title('Audio check');window.geometry('760x440')
        text=tk.Text(window,wrap='word',font=('Consolas',11));text.pack(fill='both',expand=True)
        value='\n'.join(info);text.insert('1.0',value);text.configure(state='disabled')
        def copy():
            window.clipboard_clear();window.clipboard_append(value)
        tk.Button(window,text='Copy diagnostic details',command=copy).pack(pady=6)
    def live(self):
        self.refresh()
        if self.cable is None:
            self.unlock_for_edit();messagebox.showwarning('Virtual microphone required','VB-CABLE is not detected. Install the included driver, reboot if requested, then reopen the deck. In your game or voice app, select CABLE Output as the microphone.');return False
        return self.activate(True)
    def activate(self,live):
        try:
            if live:
                mic=self.ins.get(self.micvar.get())
                if mic is None:raise ValueError('Select your actual microphone')
                monitor=self.outs.get(self.outvar.get())
                self.mix.start(self.cable,mic,monitor=monitor)
                self.active_mic=self.micvar.get()
                self.active_output=next((n for n,i in self.outs.items() if i==self.cable),'CABLE Input')
                self.active_listen=self.outvar.get() if self.mix.monitor is not None else ''
                if self.mix.monitor_error:self.unlock_for_edit();messagebox.showwarning('Monitor output', 'Virtual mic is live, but local listening failed: '+self.mix.monitor_error)
            else:
                out=self.outs.get(self.outvar.get())
                if out is None:raise ValueError('Select a headphone or speaker output')
                self.mix.start(out)
                self.active_mic='';self.active_output=self.outvar.get();self.active_listen=self.outvar.get()
            self.route='live' if live else 'preview'
            self.status.config(text='●  LIVE / CABLE' if live else '●  PREVIEW ONLY',fg='#40cba8' if live else '#59a6ff')
            self.hint.config(text='LIVE: microphone + pads to virtual mic • pads only to LISTEN OUT' if live else 'Preview only: microphone is not captured. Click a pad to listen.')
            return True
        except Exception as e:
            self.route='off';self.status.config(text='●  AUDIO ERROR',fg='#ff4d6d');messagebox.showerror('Audio setup',str(e));return False
    def disconnect(self):
        self.unlock_for_edit()
        self.mix.stop();self.pending_pad=None;self.flash_until=0;self.paint_states();self.route='off';self.active_mic='';self.active_output='';self.active_listen='';self.status.config(text='●  OFFLINE',fg=MUTED)
        self.hint.config(text='Disconnected. Click a pad to preview, or start live mic.')
    def mute(self):
        self.mix.muted=not self.mix.muted
        self.mix.reset_voice()
        self.mutebtn.config(text='UNMUTE MIC' if self.mix.muted else 'MUTE MIC',bg='#bd294a' if self.mix.muted else '#2a2a38')
    def bank_count(self):
        return max(1,(len(self.rows)+BANK_SIZE-1)//BANK_SIZE)
    def visible_rows(self):
        self.pad_bank=max(0,min(self.pad_bank,self.bank_count()-1))
        start=self.pad_bank*BANK_SIZE
        return self.rows[start:start+BANK_SIZE]
    def change_bank(self,delta):
        self.pad_bank=max(0,min(self.bank_count()-1,self.pad_bank+delta));self.draw()
    def layout_pads(self):
        count=len(self.visible_rows())
        nrows=8 if self.bank_count()>1 else max(4,(count+PAD_COLUMNS-1)//PAD_COLUMNS)
        w,h=self.pad_available
        # Thick gutters and square keys; both dimensions bound size.
        self.pad_size=max(13,min(112,(w-PAD_COLUMNS*6-8)//PAD_COLUMNS,(h-nrows*6-8)//nrows))
        return nrows
    def resize_pads(self,e):
        if self.closed:return
        if e.width<80 or e.height<60:return
        old=self.pad_size;self.pad_available=(e.width,e.height);self.layout_pads()
        if self.pad_size!=old:
            if self.resize_job:self.root.after_cancel(self.resize_job)
            self.resize_job=self.root.after(85,self.draw)
    def pad_hover(self,row,index):
        if self.mix.active_id is None:
            self.hint.config(text=f'{index:02} / {row["label"]} / {row["seconds"]:.1f}s / {valid_keybind(row) or "unbound"}')
    def draw(self):
        if self.closed:return
        if self.resize_job is not None:
            try:self.root.after_cancel(self.resize_job)
            except tk.TclError:pass
        self.resize_job=None
        visible=self.visible_rows();nrows=self.layout_pads();s=self.pad_size
        for child in self.grid.winfo_children():child.destroy()
        self.padwidgets={}
        for c in range(PAD_COLUMNS):self.grid.columnconfigure(c,weight=0,uniform='pad')
        for i in range(nrows*PAD_COLUMNS):
            row=visible[i] if i<len(visible) else None
            cv=tk.Canvas(self.grid,width=s,height=s,bg='#090b13',highlightthickness=0,cursor='hand2' if row else 'arrow')
            cv.grid(row=i//PAD_COLUMNS,column=i%PAD_COLUMNS,padx=3,pady=3)
            b=max(2,min(8,s//12));edge=max(1,b//2)
            cv.create_rectangle(1,2,s-1,s-1,fill='#04050a',outline='#222536',width=1,tags='shadow')
            cv.create_polygon(b,1,s-b,1,s-1,b,s-1,s-b,s-b,s-1,b,s-1,1,s-b,1,b,
                              fill='#282c3d',outline='#44495e',width=edge,tags='rim')
            cv.create_rectangle(b+1,b+1,s-b-1,s-b-2,fill='#202333',outline='#292c3e',width=1,tags='face')
            cv.create_line(b+2,b+2,s-b-2,b+2,fill='#4a4f63',width=1,tags='bevel')
            cv.create_line(b+2,s-b-3,s-b-2,s-b-3,fill='#090b15',width=1,tags='bottom')
            if row is None:
                cv.itemconfigure('rim',fill='#20222e',outline='#34394d')
                cv.itemconfigure('face',fill='#171925',outline='#292c3e')
                cv.itemconfigure('bevel',fill='#303345')
                continue
            ident=row['id'];color=pad_color(row);index=self.pad_bank*BANK_SIZE+i+1
            shortcut=compact_keybind(valid_keybind(row))
            # A colored but dim edge LED identifies the pad's own RGB color.
            led=max(2,s//15);cv.create_rectangle(s-b-led*2-2,b+5,s-b-2,b+5+led,fill=shade(color,.34),outline='',tags='led')
            if s>=65:
                cv.create_text(b+6,b+10,text=f'{index:02}',font=('Consolas',8,'bold'),fill='#a8a8bc',anchor='w',tags='number')
                cv.create_text(s/2,s*.24,text=shortcut,font=('Consolas',max(7,min(10,(s-16)//max(1,len(shortcut)))),'bold'),fill='#a8a8bc',tags='hotkey')
                font_size=max(9,min(13,s//10))
                chars=max(5,(s-2*b-7)//max(5,round(font_size*.61)))
                wrapped=textwrap.wrap(row['label'],width=chars,break_long_words=True) or ['']
                if len(wrapped)>2:wrapped=wrapped[:2];wrapped[1]=wrapped[1][:max(1,chars-1)]+'…'
                cv.create_text(s/2,s*.55,text='\n'.join(wrapped),font=('Bahnschrift',font_size,'bold'),fill='#dadbe9',justify='center',tags='label')
                cv.create_text(s/2,s-b-10,text=f'{row["seconds"]:.1f}s',font=('Consolas',7),fill='#818399',tags='duration')
            elif s>=36:
                key=shortcut if len(shortcut)<=7 else shortcut[:6]+'…'
                cv.create_text(s/2,s*.28,text=key,font=('Consolas',7,'bold'),fill='#a8a8bc',tags='hotkey')
                chars=max(4,(s-7)//5)
                label=row['label'] if len(row['label'])<=chars else row['label'][:chars-1]+'…'
                cv.create_text(s/2,s*.64,text=label,font=('Bahnschrift',8,'bold'),fill='#dadbe9',width=s-4,justify='center',tags='label')
            else:
                # Extra-large banks on a short screen: compact index/key, full text on hover.
                key=shortcut if len(shortcut)<=3 else f'{index:02}'
                cv.create_text(s/2,s/2,text=key,font=('Consolas',7,'bold'),fill='#dadbe9',tags='hotkey')
            cv.bind('<Button-1>',lambda e,r=row:self.hit_mouse(e,r))
            cv.bind('<Button-3>',lambda e,r=row:self.context(e,r))
            cv.bind('<Enter>',lambda _e,r=row,i=index:self.pad_hover(r,i))
            self.padwidgets[ident]=(cv,color,None)
        banks=self.bank_count()
        self.count.config(text=f'{len(self.rows):02} PADS')
        start=self.pad_bank*BANK_SIZE+1 if visible else 0
        end=self.pad_bank*BANK_SIZE+len(visible) if visible else 0
        self.bankstatus.config(text=f'BANK {self.pad_bank+1:02}/{banks:02}   /   {start:02}–{end:02}')
        self.prevbank.config(state='normal' if self.pad_bank>0 else 'disabled')
        self.nextbank.config(state='normal' if self.pad_bank+1<banks else 'disabled')
        self.paint_states()
    def paint_pad(self,ident,active,flash=False):
        if ident not in self.padwidgets:return
        cv,color,old=self.padwidgets[ident]
        state=(active,flash)
        if state==old:return
        self.padwidgets[ident]=(cv,color,state)
        if active:
            cv.itemconfigure('rim',fill=shade(color,.60),outline=color,width=2)
            cv.itemconfigure('face',fill=shade(color,1.0 if flash==1 else .77) if flash else shade(color,.66),outline=color)
            cv.itemconfigure('led',fill='#ffffff' if flash else color)
            cv.itemconfigure('bevel',fill='#ffffff' if flash else color)
            cv.itemconfigure('label',fill='#111018')
            cv.itemconfigure('hotkey',fill='#111018')
            cv.itemconfigure('number',fill='#111018')
            cv.itemconfigure('duration',fill='#111018')
        else:
            cv.itemconfigure('rim',fill='#282c3d',outline='#44495e',width=1)
            cv.itemconfigure('face',fill='#202333',outline='#292c3e')
            cv.itemconfigure('led',fill=shade(color,.34))
            cv.itemconfigure('bevel',fill='#4a4f63')
            cv.itemconfigure('label',fill='#dadbe9')
            cv.itemconfigure('hotkey',fill='#a8a8bc')
            cv.itemconfigure('number',fill='#a8a8bc')
            cv.itemconfigure('duration',fill='#818399')
    def paint_states(self):
        now=time.monotonic()
        active=self.mix.active_id
        if self.pending_pad is not None:
            if active==self.pending_pad:self.pending_pad=None
            elif now-self.pending_at<.16:active=self.pending_pad
            else:self.pending_pad=None
        for ident in self.padwidgets:
            self.paint_pad(ident,ident==active,(1+self.flash_seq%2) if ident==active and now<self.flash_until else 0)
    def hit_mouse(self,event,row):
        event.widget.focus_set();self.hit(row)
    def hit(self,row):
        if self.route=='off' and not self.activate(False):return
        ident=row['id']
        self.pending_pad=ident;self.pending_at=time.monotonic();self.flash_until=self.pending_at+.16;self.flash_seq+=1
        self.paint_states();self.root.update_idletasks()
        try:
            if ident not in self.buffers:
                self.buffers[ident]=load_clip(CLIPS/(ident+'.wav'))
                while sum(x.nbytes for x in self.buffers.values())>96*1024*1024 and len(self.buffers)>1:
                    old=next(k for k in self.buffers if k!=ident);self.buffers.pop(old)

            peak,rms=self.mix.play(ident,self.buffers[ident]);self.last_label=row['label']
            hint=f'NOW PLAYING / {row["label"]} / {len(self.buffers[ident])/RATE:.2f}s'
            if ident not in self.padwidgets:hint+=f' / BANK {self.rows.index(row)//BANK_SIZE+1:02}'
            if self.mix.pad_gain<.025 or self.mix.master<.025:hint+=' / Raise PADS or MASTER: volume is very low!'
            elif rms<.001:hint+=' / Source is nearly silent: re-import the original or trim again.'
            self.hint.config(text=hint)
        except Exception as e:
            self.unlock_for_edit();self.pending_pad=None;self.flash_until=0;self.paint_states();messagebox.showerror('Pad',str(e))
    def stop_pads(self):
        self.mix.stop_pads();self.pending_pad=None;self.flash_until=0
        for ident in self.padwidgets:self.paint_pad(ident,False)
        self.hint.config(text='Pads stopped. Mic routing unchanged.')
    def context(self,event,row):
        if not self.unlock_for_edit():return
        m=tk.Menu(self.root,tearoff=False,bg=PANEL,fg=TEXT)
        m.add_command(label='Set keybind…',command=lambda:self.set_keybind(row))
        m.add_command(label='Clear keybind',command=lambda:self.assign_keybind(row,None))
        m.add_separator()
        m.add_command(label='Rename pad',command=lambda:self.rename(row))
        m.add_command(label='Remove from deck',command=lambda:self.remove(row))
        m.tk_popup(event.x_root,event.y_root)
    def assign_keybind(self,row,value):
        if not self.unlock_for_edit():raise RuntimeError('Release PAD LOCK first.')
        key=normalize_keybind(value)
        if key:
            conflict=next((r for r in self.rows if r['id']!=row['id'] and valid_keybind(r)==key),None)
            if conflict:raise ValueError(f'{key} is already assigned to {conflict["label"]}. Clear that pad first.')
        row['keybind']=key
        save_catalog(self.rows);self.draw()
        self.hint.config(text=f'{row["label"]} / keybind: {key or "unbound"}')
    def set_keybind(self,row):
        if not self.unlock_for_edit():return
        dlg=tk.Toplevel(self.root);dlg.title('Set pad keybind');dlg.transient(self.root)
        dlg.configure(bg=PANEL,padx=22,pady=18);dlg.resizable(False,False)
        tk.Label(dlg,text=row['label'],font=('Bahnschrift',17,'bold'),fg=TEXT,bg=PANEL,wraplength=380).pack()
        tk.Label(dlg,text='Press a letter, number, or F1–F12 with optional Ctrl, Alt, or Shift.',fg=MUTED,bg=PANEL,wraplength=380,justify='center').pack(pady=(8,10))
        pending=[valid_keybind(row)]
        key_label=tk.Label(dlg,text=pending[0] or 'UNBOUND',font=('Consolas',22,'bold'),fg='#40cba8',bg='#0b0c13',padx=25,pady=12);key_label.pack(fill='x')
        feedback=tk.Label(dlg,text='Escape cancels. Shortcuts work only while Soundboard is focused.',fg=MUTED,bg=PANEL,wraplength=380,justify='center');feedback.pack(pady=9)
        buttons=tk.Frame(dlg,bg=PANEL);buttons.pack(fill='x')
        def commit():
            try:self.assign_keybind(row,pending[0])
            except ValueError as exc:feedback.config(text=str(exc),fg='#ff69c6');return
            dlg.destroy()
        def clear():
            self.assign_keybind(row,None);dlg.destroy()
        save=self.button(buttons,'ASSIGN',commit,'#286958');save.pack(side='left',expand=True,fill='x',padx=4)
        self.button(buttons,'CLEAR',clear).pack(side='left',expand=True,fill='x',padx=4)
        self.button(buttons,'CANCEL',dlg.destroy).pack(side='left',expand=True,fill='x',padx=4)
        def capture(event):
            if event.keysym=='Escape':dlg.destroy();return 'break'
            value=event_keybind(event)
            if value:
                pending[0]=value;key_label.config(text=value)
                conflict=next((r for r in self.rows if r['id']!=row['id'] and valid_keybind(r)==value),None)
                save.config(state='disabled' if conflict else 'normal')
                feedback.config(text=(f'Already assigned to {conflict["label"]}. Clear that pad first.' if conflict else 'Ready to assign.'),fg='#ff69c6' if conflict else '#40cba8')
            return 'break'
        dlg.bind('<KeyPress>',capture)
        dlg.protocol('WM_DELETE_WINDOW',dlg.destroy);dlg.update_idletasks();dlg.grab_set();dlg.focus_set()
        self.root.wait_window(dlg)
    def rename(self,row):
        if not self.unlock_for_edit():return
        name=simpledialog.askstring('Rename pad','New label:',initialvalue=row['label'],parent=self.root)
        if name and name.strip():row['label']=name.strip()[:80];save_catalog(self.rows);self.draw()
    def remove(self,row):
        if not self.unlock_for_edit():return
        if messagebox.askyesno('Remove pad',f'Remove {row["label"]} from the deck? Audio file stays on disk.'):
            self.rows.remove(row);save_catalog(self.rows);self.draw()
    def add(self):
        if not self.unlock_for_edit():return
        paths=filedialog.askopenfilenames(title='Import your own sound files',filetypes=[('Audio','*.wav *.mp3 *.ogg *.flac *.m4a *.aac *.opus'),('All files','*.*')])
        if not paths:return
        errors=[]
        for p in paths:
            trim=simpledialog.askstring('Trim '+Path(p).name,'Enter start and end seconds, separated by a comma. Max 180 seconds (3 minutes).',initialvalue='0,180',parent=self.root)
            if trim is None:continue
            try:
                start,end=[float(v.strip()) for v in trim.split(',')]
                self.rows.append(import_clip(p,start,end))
            except Exception as e:errors.append(f'{Path(p).name}: {e}')
        migrate_keybinds(self.rows);save_catalog(self.rows);self.draw()
        self.hint.config(text='Imported audio. Each new pad is limited to 180 seconds and peak-limited.')
        if errors:messagebox.showwarning('Import issues','\n'.join(errors))
    def update_shared(self):
        if not self.unlock_for_edit():return
        if self.staged_update is not None:
            self.restart_update();return
        self.update_btn.config(state='disabled');self.hint.config(text='Checking for Soundboard updates...')
        def worker():
            try:release=updater.check_release()
            except Exception as exc:
                detail=str(exc)
                self.root.after(0,lambda:self.finish_update(None,detail));return
            self.root.after(0,lambda:self.finish_update(release,None))
        threading.Thread(target=worker,daemon=True).start()
    def finish_update(self,release,error):
        if not self.unlock_for_edit():return
        self.update_btn.config(state='normal')
        self.hint.config(text='Update check complete. Your sound library is unchanged.')
        if error:messagebox.showwarning('Update check incomplete',error);return
        if not release:messagebox.showinfo('Soundboard updates','You are up to date. Your sound library is unchanged.');return
        if not release.get('asset') or not getattr(sys,'frozen',False):
            if messagebox.askyesno('Manual update required',f'Soundboard {release["version"]} is available, but a verified in-app download is unavailable. Open the official release page?'):
                webbrowser.open(release['page'])
            return
        try:updater.allowed_target(sys.executable)
        except ValueError:
            if messagebox.askyesno('Portable app update',f'Soundboard {release["version"]} is available. Open the official release page to update this portable copy?'):
                webbrowser.open(release['page'])
            return
        if not messagebox.askyesno('Download update',f'Download and verify Soundboard {release["version"]} now? Your audio, settings and current call remain unchanged until you explicitly restart.'):return
        self.update_btn.config(state='disabled');self.hint.config(text='Downloading and verifying update...')
        def progress(done,total):
            self.root.after(0,lambda:self.hint.config(text=f'Downloading update / {100*done/total:.0f}%'))
        def worker():
            try:stage=updater.stage_release(release,ROOT,sys.executable,progress)
            except Exception as exc:
                detail=str(exc);self.root.after(0,lambda:self.stage_finished(None,detail));return
            self.root.after(0,lambda:self.stage_finished(stage,None))
        threading.Thread(target=worker,daemon=True).start()
    def stage_finished(self,stage,error):
        if not self.unlock_for_edit():return
        self.update_btn.config(state='normal')
        if error:
            self.hint.config(text='Update failed. Your installed app is unchanged.')
            messagebox.showerror('Update download failed',error);return
        self.staged_update=stage
        self.hint.config(text='Update verified / restart when ready. Your current call is unchanged.')
        self.update_btn.config(text='APPLY UPDATE')
        self.restart_update()
    def restart_update(self):
        if not self.unlock_for_edit():return
        if self.staged_update is None:return
        if messagebox.askyesno('Restart Soundboard?', 'Install the verified update and restart now? Audio will disconnect briefly. No driver, admin or library changes.'):
            try:updater.launch_helper(self.staged_update)
            except Exception as exc:messagebox.showerror('Cannot restart',str(exc));return
            self.close()
    def key(self,e):
        # No app-wide OS hotkey hook: Tk events only when the deck has focus.
        if self.root.grab_current() is not None:return
        if isinstance(e.widget,(tk.Entry,tk.Text,tk.Spinbox,tk.Scale,ttk.Entry,ttk.Combobox,ttk.Spinbox)):return
        if e.keysym=='Escape':
            self.stop_pads()
            if self.tabs.select()==str(self.beatpage):self.lab.stop()
            return 'break'
        if self.tabs.select()!=str(self.padpage):return
        value=event_keybind(e)
        if value:
            if self.lock_keys and value==hotkeys.EMERGENCY:
                self.disable_pad_lock('Emergency unlock');return 'break'
            if value in self.lock_keys:return 'break'  # WM_HOTKEY owns this key while locked
            row=next((r for r in self.rows if valid_keybind(r)==value),None)
            if row:self.hit(row);return 'break'
    def tick(self):
        if self.closed:return
        self.poll_pad_lock()
        self.lab.tick()
        self.beatstatus.config(text=('BEAT CABLE' if self.mix.beat.send_to_cable else 'BEAT LOCAL') if self.mix.beat.active or self.mix.beat.performance_active else '')
        # A modal or focused editor must never retain globally registered keys.
        if self.lock_keys and self.root.grab_current() is not None:self.unlock_for_edit()
        self.paint_states()
        m=self.mix
        for prop,(cv,fill) in self.meters.items():cv.coords(fill,0,0,meter_width(getattr(m,prop),74),7)
        if self.route=='live':
            monitor='OFF' if not m.monitor_enabled else ('READY' if m.monitor is not None else 'UNAVAILABLE')
            health=f'LIVE / MONITOR {monitor} / PADS {m.pad_gain*100:.0f}% / MASTER {m.master*100:.0f}%'
        elif self.route=='preview':health='PREVIEW / local listening only'
        else:health='Audio idle'
        if self.route!='off' and m.last_output_at and time.monotonic()-m.last_output_at>1.5:health+=' / OUTPUT CALLBACK STALLED'
        elif m.output_underflows:health+=f' / Output underruns: {m.output_underflows}'
        self.health.config(text=health)
        if self.mix.error:
            err=self.mix.error;self.disable_pad_lock('Audio error');self.disconnect();self.mix.error='';self.hint.config(text='Audio stopped: '+err)
        self.tick_job=self.root.after(25,self.tick)
    def close(self):
        self.closed=True
        self.pad_lock.stop()
        self.lab.close()
        for job in (self.resize_job,self.tick_job):
            if job is not None:
                try:self.root.after_cancel(job)
                except tk.TclError:pass
        try:
            p=ROOT/'levels.json';p.write_text(json.dumps({k:getattr(self.mix,k) for k in ('mic_gain','pad_gain','master')}))
        except Exception:pass
        self.mix.stop();self.root.destroy()

if __name__=='__main__':
    import ctypes
    if len(sys.argv)==3 and sys.argv[1]=='--apply-update':
        try:updater.apply_update(sys.argv[2],ROOT)
        except Exception as exc:
            ctypes.windll.user32.MessageBoxW(None,'Update failed; previous version retained or restored. '+str(exc),'Soundboard update',0x10)
            sys.exit(1)
        sys.exit(0)
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.CreateMutexW.restype=ctypes.c_void_p
    mutex_name='Local\\SOUNDBOARD_SELFTEST_SINGLE_INSTANCE' if '--self-test' in sys.argv else 'Local\\SOUNDBOARD_SINGLE_INSTANCE'
    mutex=k.CreateMutexW(None,False,mutex_name)
    if ctypes.get_last_error()==183:sys.exit(0)
    root=tk.Tk()
    board=Board(root)
    if '--self-test' in sys.argv:
        root.withdraw();root.update()
        assert all(load_clip(CLIPS/(row['id']+'.wav')).size for row in board.rows)
        assert board.outs and len(board.tabs.tabs())==2 and len(board.lab.editor.padwidgets)==128 and len(board.lab.widgets)==64
        assert not board.mix.beat.active and not board.mix.beat.send_to_cable and not board.pad_lock.active
        board.close();sys.exit(0)
    root.mainloop()


