import os, sys, json, wave, queue, shutil, uuid, subprocess, math, threading, webbrowser, time
import shared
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
COLORS = ['#ff69c6','#ffdf66','#40e3c0','#59a6ff','#b992ff','#ff975f']
def pad_color(row):
    name=row['label'].lower();category=row['category'].lower()
    if 'slip' in name or any(w in name for w in ('impact','bonk','thud','fall','crash')):return '#ffdf66'
    if any(w in name for w in ('fart','diarrhea','diarrhoea','toot','poop','shit','plumbing','sputter')) or category=='toilet':return '#ff69c6'
    if category=='sci-fi':return '#a98cff'
    if category=='cartoon':return '#40e3c0'
    if category=='nature':return '#59c6ff'
    if category=='reactions':return '#ffdf66'
    return COLORS[sum(map(ord,row['label']))%len(COLORS)]
def shade(hexcolor,amount):
    rgb=[int(hexcolor[i:i+2],16) for i in (1,3,5)]
    return '#'+''.join(f'{max(0,min(255,int(x*amount))):02x}' for x in rgb)
BG = '#0a0a10'
PANEL = '#15151e'
TEXT = '#f4f0f5'
MUTED = '#9694a8'

def load_catalog():
    # An empty catalog is a real user choice, not a signal to reseed sounds.
    if CATALOG.exists():
        rows=json.loads(CATALOG.read_text(encoding='utf-8-sig'))
        return [x for x in rows if (CLIPS/(x['id']+'.wav')).exists()]
    rows=[]
    # Existing clips or levels without a catalog are also prior user data.
    # Never silently rebuild or replace such a library.
    if not any(CLIPS.iterdir()) and not (ROOT/'levels.json').exists():
        starter=BUNDLE/'shared'
        entries=list((starter/'entries').glob('*.json'))
        if len(entries)!=1:raise ValueError('Release must contain exactly one starter sound')
        path=entries[0]
        data=(starter/'clips'/(path.stem+'.wav')).read_bytes()
        e=shared.validate_entry(json.loads(path.read_text(encoding='utf-8')),path.stem,data)
        shared.install_clips(rows,CLIPS,[(e,data)])
    save_catalog(rows)
    return rows

def save_catalog(rows):
    tmp = CATALOG.with_suffix('.new')
    tmp.write_text(json.dumps(rows,indent=2,ensure_ascii=False),encoding='utf-8')
    tmp.replace(CATALOG)

def load_clip(path):
    with wave.open(str(path),'rb') as f:
        if f.getsampwidth()!=2: raise ValueError('PCM 16-bit required')
        sr = f.getframerate()
        x = np.frombuffer(f.readframes(f.getnframes()),dtype='<i2').astype(np.float32).reshape(-1,f.getnchannels()).mean(1)/32768.
    if sr != RATE:
        x=np.interp(np.arange(round(len(x)*RATE/sr))*sr/RATE,np.arange(len(x)),x).astype(np.float32)
    return x

def import_clip(path,start=0.,end=180.):
    start=float(start);end=float(end)
    if not 0<=start<end or end-start>180:raise ValueError("Trim range must be positive and no longer than 180 seconds")
    ident='local_'+uuid.uuid4().hex
    out=CLIPS/(ident+'.wav')
    ff=shutil.which('ffmpeg')
    if not ff:
        candidate=Path(os.environ.get('LOCALAPPDATA',''))/'Microsoft'/'WinGet'/'Links'/'ffmpeg.exe'
        if candidate.exists():ff=str(candidate)
    if not ff and Path(path).suffix.lower()=='.wav':
        x=load_clip(Path(path))[round(start*RATE):round(end*RATE)]
        if not len(x):raise ValueError('Empty audio')
        pcm=(x*min(1,.28/max(1e-9,float(np.max(np.abs(x)))))*32767).astype('<i2')
        with wave.open(str(out),'wb') as f:
            f.setnchannels(1);f.setsampwidth(2);f.setframerate(RATE);f.writeframes(pcm.tobytes())
        return dict(id=ident,label=Path(path).stem.replace('_',' ')[:80],category='custom',seconds=round(len(x)/RATE,2))
    if not ff: raise ValueError('FFmpeg not found. Run Setup.cmd or import PCM16 WAV.')
    cmd=[ff,'-nostdin','-hide_banner','-loglevel','error','-ss',str(start),'-i',str(path),'-t',str(end-start),'-vn','-ac','1','-ar',str(RATE),'-c:a','pcm_s16le',str(out)]
    try:
        subprocess.run(cmd,check=True,timeout=60,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),capture_output=True)
        samples=load_clip(out)
        if not len(samples): raise ValueError('Empty audio')
        peak=float(np.max(np.abs(samples)))
        # Keep reaction clips below a comfortable peak, without making quiet clips loud.
        if peak>.28:
            pcm=np.asarray(samples*(.28/peak)*32767,dtype='<i2')
            with wave.open(str(out),'wb') as f:
                f.setnchannels(1); f.setsampwidth(2);f.setframerate(RATE);f.writeframes(pcm.tobytes())
        return dict(id=ident,label=Path(path).stem.replace('_',' '),category='custom',seconds=round(len(samples)/RATE,2))
    except Exception:
        out.unlink(missing_ok=True);raise

class Mixer:
    def __init__(self):
        self.commands=queue.SimpleQueue()
        self.micq=queue.Queue(maxsize=6)
        self.clip=None;self.pos=0;self.active_id=None
        self.mic_gain=1.25; self.pad_gain=.35; self.master=.95; self.muted=False
        self.effect='Clean'; self.phase=0; self.delay=np.zeros(14400,np.float32);self.delay_pos=0
        self.pitchbuf=np.zeros(8192,np.float32);self.pitchpos=0;self.pitchphase=0.;self.podium_state=np.zeros((3,2),np.float64);self.podium_gain=1.;self.level=0.;self.input=None;self.output=None;self.monitor=None;self.live=False;self.error=''
        self.monitor_enabled=True;self.monitorq=queue.Queue(maxsize=5);self.monitor_error=''
    def receive(self,indata,frames,time,status):
        if self.muted:return
        x=indata[:,0].copy()
        try:self.micq.put_nowait(x)
        except queue.Full:
            try:self.micq.get_nowait()
            except queue.Empty:pass
            try:self.micq.put_nowait(x)
            except queue.Full:pass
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
    def podium_filter(self,x,index,kind,freq,q=.707,gain=0.):
        w=2*np.pi*freq/RATE;c=np.cos(w);sn=np.sin(w);alpha=sn/(2*q)
        if kind=='highpass':
            b0=(1+c)/2;b1=-(1+c);b2=b0;a0=1+alpha;a1=-2*c;a2=1-alpha
        elif kind=='lowpass':
            b0=(1-c)/2;b1=1-c;b2=b0;a0=1+alpha;a1=-2*c;a2=1-alpha
        else:
            A=10**(gain/40);b0=1+alpha*A;b1=-2*c;b2=1-alpha*A;a0=1+alpha/A;a1=-2*c;a2=1-alpha/A
        b0,b1,b2,a1,a2=(k/a0 for k in (b0,b1,b2,a1,a2));z1,z2=self.podium_state[index]
        out=np.empty(len(x),np.float32)
        for i,v in enumerate(x):
            y=b0*v+z1;z1=b1*v-a1*y+z2;z2=b2*v-a2*y;out[i]=y
        self.podium_state[index]=(z1,z2)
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
    def fx(self,x):
        if self.effect=='Podium':return self.podium(x)
        if self.effect=='Masked Hero':
            return np.tanh(self.pitch(x,.73)*2)*.53
        if self.effect=='Demon':
            return np.tanh(self.pitch(x,.58)*3.4)*.48
        if self.effect=='Alien':
            a=self.pitch(x,1.24)
            t=(np.arange(len(x))+self.phase)*2*np.pi*32/RATE
            self.phase=(self.phase+len(x))%RATE
            return (a*(.55+.45*np.sin(t))).astype(np.float32)
        if self.effect=='High Pitch':return self.pitch(x,1.38)
        if self.effect=='Deep Voice':return self.pitch(x,.82)
        if self.effect=='Radio':
            return np.tanh(np.diff(x,prepend=x[0])*9).astype(np.float32)*.42
        if self.effect=='Robot':
            t=(np.arange(len(x))+self.phase)*2*np.pi*55/RATE
            self.phase=(self.phase+len(x))%RATE
            return (x*(.35+.65*np.sin(t))).astype(np.float32)
        if self.effect in ('Echo','Cavern'):
            indices=(np.arange(len(x))+self.delay_pos)%len(self.delay)
            d=self.delay[indices].copy()
            self.delay[indices]=x+d*.25
            self.delay_pos=(self.delay_pos+len(x))%len(self.delay)
            return x+d*(.32 if self.effect=='Echo' else .55)
        if self.effect=='Crunch':
            return np.tanh(x*5)*.45
        return x
    def monitor_transmit(self,outdata,frames,time,status):
        outdata.fill(0)
        try:a=self.monitorq.get_nowait()
        except queue.Empty:return
        if self.monitor_enabled:
            n=min(frames,len(a));outdata[:n]=a[:n,None]
    def render(self,frames):
        while True:
            try:c=self.commands.get_nowait()
            except queue.Empty:break
            if c[0]=='play':self.active_id,self.clip,self.pos=c[1],c[2],0
            if c[0]=='stop':self.clip=None;self.active_id=None;self.pos=0
        y=np.zeros(frames,dtype=np.float32)
        if self.live and not self.muted:
            try:x=self.micq.get_nowait()
            except queue.Empty:x=None
            if x is not None:
                n=min(frames,len(x));y[:n]=self.fx(x[:n])*self.mic_gain
        elif self.muted:
            while True:
                try:self.micq.get_nowait()
                except queue.Empty:break
        pad=np.zeros(frames,dtype=np.float32)
        if self.clip is not None:
            n=min(frames,len(self.clip)-self.pos)
            pad[:n]=self.clip[self.pos:self.pos+n]*self.pad_gain
            y+=pad
            self.pos+=n
            if self.pos>=len(self.clip):self.clip=None;self.active_id=None
        if self.monitor is not None:
            # The monitor intentionally receives only the pad bus, never the mic.
            a=np.clip(pad*self.master,-.82,.82)
            if not self.monitor_enabled:a.fill(0)
            try:self.monitorq.put_nowait(a)
            except queue.Full:
                try:self.monitorq.get_nowait()
                except queue.Empty:pass
                try:self.monitorq.put_nowait(a)
                except queue.Full:pass
        y=y*self.master
        # Smooth limiting of loud peaks, leaving normal conversational speech linear.
        a=np.abs(y); y=np.where(a>.65,np.sign(y)*(.65+.17*np.tanh((a-.65)/.17)),y).astype(np.float32)
        self.level=float(np.max(np.abs(y))) if len(y) else 0.
        return y
    def transmit(self,outdata,frames,time,status):
        try:outdata[:]=self.render(frames)[:,None]
        except Exception as e:
            outdata.fill(0); self.error=str(e)
    def start(self,output,mic=None,monitor=None):
        self.stop()
        self.live=mic is not None
        self.error='';self.monitor_error=''
        try:
            if mic is not None:
                self.input=sd.InputStream(device=mic,channels=1,samplerate=RATE,blocksize=BLOCK,dtype='float32',callback=self.receive)
                self.input.start()
            channels=min(2,int(sd.query_devices(output)['max_output_channels']))
            self.output=sd.OutputStream(device=output,channels=channels,samplerate=RATE,blocksize=BLOCK,dtype='float32',callback=self.transmit)
            self.output.start()
            if mic is not None and monitor is not None and monitor!=output:
                try:
                    ch=min(2,int(sd.query_devices(monitor)['max_output_channels']))
                    self.monitor=sd.OutputStream(device=monitor,channels=ch,samplerate=RATE,blocksize=BLOCK,dtype='float32',callback=self.monitor_transmit)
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
        self.monitorq=queue.Queue(maxsize=5)
        self.clip=None;self.active_id=None
        self.commands=queue.SimpleQueue();self.micq=queue.Queue(maxsize=6)
        self.delay.fill(0);self.delay_pos=0;self.pitchbuf.fill(0);self.pitchpos=0;self.pitchphase=0.;self.podium_state.fill(0);self.podium_gain=1.
        self.level=0.
    def play(self,ident,x):
        self.commands.put(('play',ident,x))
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

class Board:
    def __init__(self,root):
        self.root=root; self.rows=load_catalog()
        self.buffers={}
        self.mix=Mixer()
        try:
            settings=json.loads((ROOT/'levels.json').read_text())
            for k,limit in [('mic_gain',3),('pad_gain',1),('master',1)]:
                if k in settings:setattr(self.mix,k,min(limit,max(0,float(settings[k]))))
        except Exception:pass
        self.route='off';self.padwidgets={};self.current=None;self.pending_pad=None;self.pending_at=0.;self.flash_until=0.;self.flash_seq=0;self.pad_cols=8;self.pad_size=115;self.resize_job=None
        root.title('Soundboard');root.geometry('1250x850');root.minsize(820,580);root.configure(bg=BG)
        style=ttk.Style();style.theme_use('clam')
        style.configure('TCombobox',fieldbackground='#20202b',background='#242432',foreground=TEXT,arrowcolor=TEXT,bordercolor='#383847')
        style.map('TCombobox',fieldbackground=[('readonly','#20202b')],foreground=[('readonly',TEXT)],selectbackground=[('readonly','#20202b')],selectforeground=[('readonly',TEXT)])
        try:root.iconbitmap(str(BUNDLE/'assets'/'soundboard.ico'))
        except tk.TclError:pass
        root.option_add('*TCombobox*Listbox.background','#20202b')
        root.option_add('*TCombobox*Listbox.foreground',TEXT)
        self.top=tk.Frame(root,bg=BG);self.top.pack(fill='x',padx=22,pady=(18,10))
        title=tk.Frame(self.top,bg=BG);title.pack(side='left')
        tk.Label(title,text='SOUNDBOARD',font=('Bahnschrift',28,'bold'),fg=TEXT,bg=BG).pack(anchor='w')
        tk.Label(title,text='PERSONAL AUDIO  •  LIVE MIXER  /  01',font=('Consolas',10),fg='#ff4d6d',bg=BG).pack(anchor='w')
        self.status=tk.Label(self.top,text='●  OFFLINE',font=('Consolas',12,'bold'),bg=BG,fg=MUTED);self.status.pack(side='right',padx=6)
        bar=tk.Frame(root,bg=PANEL,padx=14,pady=12);bar.pack(fill='x',padx=22,pady=(0,12))
        self.micvar=tk.StringVar();self.outvar=tk.StringVar()
        for col in (1,3):bar.columnconfigure(col,weight=1)
        self.text(bar,'MIC INPUT',MUTED).grid(row=0,column=0,sticky='w',padx=(0,8))
        self.micbox=ttk.Combobox(bar,textvariable=self.micvar,state='readonly',width=32);self.micbox.grid(row=0,column=1,sticky='ew')
        self.text(bar,'LISTEN OUT',MUTED).grid(row=0,column=2,padx=(14,8))
        self.outbox=ttk.Combobox(bar,textvariable=self.outvar,state='readonly',width=32);self.outbox.grid(row=0,column=3,sticky='ew')
        self.button(bar,'↻',self.refresh).grid(row=0,column=4,padx=(8,0))
        self.button(bar,'PREVIEW',self.preview,'#4262a3').grid(row=1,column=0,columnspan=2,sticky='ew',pady=(12,0),padx=(0,5))
        self.button(bar,'START LIVE MIC',self.live,'#bd294a').grid(row=1,column=2,columnspan=2,sticky='ew',pady=(12,0),padx=(5,5))
        self.button(bar,'DISCONNECT',self.disconnect).grid(row=1,column=4,sticky='ew',pady=(12,0))
        self.refresh()
        mixbar=tk.Frame(root,bg=PANEL,padx=12,pady=8);mixbar.pack(fill='x',padx=22,pady=(0,10))
        for label,prop in [('MIC BOOST %','mic_gain'),('PADS','pad_gain'),('MASTER','master')]:
            frame=tk.Frame(mixbar,bg=PANEL);frame.pack(side='left',fill='x',expand=True,padx=5)
            self.text(frame,label,MUTED).pack(anchor='w')
            s=tk.Scale(frame,from_=0,to=(300 if prop=='mic_gain' else 100),orient='horizontal',showvalue=True,bg=PANEL,fg=TEXT,highlightthickness=0,troughcolor='#333342',activebackground='#ff4d6d',sliderrelief='flat',length=128,command=lambda v,p=prop:setattr(self.mix,p,float(v)/100))
            s.set(round(getattr(self.mix,prop)*100));s.pack(fill='x')
        ef=tk.Frame(mixbar,bg=PANEL);ef.pack(side='left',padx=10)
        self.text(ef,'VOICE FX',MUTED).pack(anchor='w')
        self.effect=tk.StringVar(value='Clean')
        cb=ttk.Combobox(ef,textvariable=self.effect,state='readonly',width=12,values=['Clean','Radio','Robot','Echo','Cavern','Crunch','Masked Hero','Demon','Alien','High Pitch','Deep Voice','Podium']);cb.pack()
        cb.bind('<<ComboboxSelected>>',lambda _:setattr(self.mix,'effect',self.effect.get()))
        self.mutebtn=self.button(ef,'MUTE MIC',self.mute);self.mutebtn.pack(fill='x',pady=(5,0))
        meter=tk.Frame(mixbar,bg=PANEL);meter.pack(side='right',padx=5)
        self.text(meter,'OUTPUT',MUTED).pack(anchor='w')
        self.meter=tk.Canvas(meter,width=90,height=18,bg='#262632',highlightthickness=0);self.meter.pack()
        self.meterfill=self.meter.create_rectangle(0,0,0,18,fill='#40cba8',outline='')
        tools=tk.Frame(root,bg=BG);tools.pack(fill='x',padx=22,pady=(0,6))
        self.count=self.text(tools,'',MUTED);self.count.pack(side='left')
        self.button(tools,'+ ADD AUDIO',self.add,'#26475b').pack(side='right',padx=4)
        self.update_btn=self.button(tools,'UPDATE',self.update_shared,'#26475b')
        self.update_btn.pack(side='right',padx=4)
        self.button(tools,'STOP ALL PADS',self.stop_pads,'#733045').pack(side='right',padx=4)
        self.hear=tk.BooleanVar(value=True)
        tk.Checkbutton(tools,text='HEAR PADS',variable=self.hear,command=lambda:setattr(self.mix,'monitor_enabled',self.hear.get()),font=('Consolas',10),bg=BG,fg='#40cba8',activebackground=BG,activeforeground=TEXT,selectcolor=PANEL).pack(side='right',padx=4)
        self.pin=tk.BooleanVar(value=False)
        tk.Checkbutton(tools,text='PIN WINDOW',variable=self.pin,command=lambda:root.attributes('-topmost',self.pin.get()),font=('Consolas',10),bg=BG,fg=MUTED,activebackground=BG,activeforeground=TEXT,selectcolor=PANEL).pack(side='right',padx=4)
        self.hint=self.text(root,'Click to play • right-click to rename/remove • keyboard shortcuts while deck is focused',MUTED);self.hint.pack(anchor='w',padx=23,pady=(0,8))
        area=tk.Frame(root,bg=BG);area.pack(fill='both',expand=True,padx=22,pady=(0,16))
        self.canvas=tk.Canvas(area,bg=BG,highlightthickness=0)
        scroll=ttk.Scrollbar(area,command=self.canvas.yview);scroll.pack(side='right',fill='y')
        self.canvas.pack(side='left',fill='both',expand=True);self.canvas.configure(yscrollcommand=scroll.set)
        self.grid=tk.Frame(self.canvas,bg=BG);self.win=self.canvas.create_window((0,0),window=self.grid,anchor='nw')
        self.grid.bind('<Configure>',lambda e:self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.canvas.bind('<Configure>',self.resize_pads)
        self.canvas.bind_all('<MouseWheel>',self.wheel)
        root.bind('<KeyPress>',self.key)
        root.protocol('WM_DELETE_WINDOW',self.close)
        self.draw()
        self.tick()
    def text(self,parent,text,fg=TEXT):
        return tk.Label(parent,text=text,font=('Consolas',10,'bold'),bg=parent.cget('bg'),fg=fg)
    def button(self,parent,text,fn,color='#2a2a38'):
        return tk.Button(parent,text=text,command=fn,bg=color,fg=TEXT,activebackground='#575767',activeforeground=TEXT,font=('Consolas',10,'bold'),relief='flat',borderwidth=0,padx=10,pady=6,cursor='hand2')
    def refresh(self):
        self.ins,self.outs=devices()
        self.micbox['values']=list(self.ins)
        public=[s for s in self.outs if 'vb-audio virtual cable' not in s.lower() and 'cable input' not in s.lower()]
        self.outbox['values']=public
        if self.micvar.get() not in self.ins:self.micvar.set(next(iter(self.ins),''))
        if self.outvar.get() not in public:self.outvar.set(next(iter(public),''))
        self.cable=next((i for n,i in self.outs.items() if 'cable input' in n.lower()),None)
    def preview(self):
        self.activate(False)
    def live(self):
        self.refresh()
        if self.cable is None:
            messagebox.showwarning('Virtual microphone required','VB-CABLE is not detected. Install the included driver, reboot if requested, then reopen the deck. In your game or voice app, select CABLE Output as the microphone.');return False
        return self.activate(True)
    def activate(self,live):
        try:
            if live:
                mic=self.ins.get(self.micvar.get())
                if mic is None:raise ValueError('Select your actual microphone')
                monitor=self.outs.get(self.outvar.get())
                self.mix.start(self.cable,mic,monitor=monitor)
                if self.mix.monitor_error:messagebox.showwarning('Monitor output', 'Virtual mic is live, but local listening failed: '+self.mix.monitor_error)
            else:
                out=self.outs.get(self.outvar.get())
                if out is None:raise ValueError('Select a headphone or speaker output')
                self.mix.start(out)
            self.route='live' if live else 'preview'
            self.status.config(text='●  LIVE / CABLE' if live else '●  PREVIEW ONLY',fg='#40cba8' if live else '#59a6ff')
            self.hint.config(text='LIVE: microphone + pads to virtual mic • pads only to LISTEN OUT' if live else 'Preview only: microphone is not captured. Click a pad to listen.')
            return True
        except Exception as e:
            self.route='off';self.status.config(text='●  AUDIO ERROR',fg='#ff4d6d');messagebox.showerror('Audio setup',str(e));return False
    def disconnect(self):
        self.mix.stop();self.pending_pad=None;self.flash_until=0;self.paint_states();self.route='off';self.status.config(text='●  OFFLINE',fg=MUTED)
        self.hint.config(text='Disconnected. Click a pad to preview, or start live mic.')
    def mute(self):
        self.mix.muted=not self.mix.muted
        self.mix.delay.fill(0);self.mix.pitchbuf.fill(0);self.mix.podium_state.fill(0);self.mix.podium_gain=1.
        self.mutebtn.config(text='UNMUTE MIC' if self.mix.muted else 'MUTE MIC',bg='#bd294a' if self.mix.muted else '#2a2a38')
    def wheel(self,e):
        self.canvas.yview_scroll(-int(e.delta/120),'units')
    def resize_pads(self,e):
        self.canvas.itemconfigure(self.win,width=e.width)
        cols=max(5,min(8,e.width//123))
        size=max(86,(e.width-cols*8-8)//cols)
        if (cols,size)!=(self.pad_cols,self.pad_size):
            self.pad_cols=cols;self.pad_size=size
            if self.resize_job:self.root.after_cancel(self.resize_job)
            self.resize_job=self.root.after(100,self.draw)
    def draw(self):
        self.resize_job=None
        for child in self.grid.winfo_children():child.destroy()
        self.padwidgets={}; cols=self.pad_cols;s=self.pad_size
        for c in range(8):self.grid.columnconfigure(c,weight=1 if c<cols else 0,uniform='pad' if c<cols else '')
        for i,row in enumerate(self.rows):
            ident=row['id'];color=pad_color(row)
            cv=tk.Canvas(self.grid,width=s,height=s,bg='#0d0d15',highlightthickness=0,cursor='hand2')
            cv.grid(row=i//cols,column=i%cols,padx=4,pady=4,sticky='n')
            cv.create_rectangle(2,3,s-2,s-2,fill='#05050b',outline='#242533',width=2,tags='shadow')
            cv.create_polygon(8,3,s-8,3,s-3,8,s-3,s-8,s-8,s-3,8,s-3,3,s-8,3,8,
                              fill='#262735',outline='#3b3d50',width=2,tags='rim')
            cv.create_rectangle(8,8,s-8,s-10,fill='#20212e',outline='#2c2d3b',width=1,tags='face')
            cv.create_line(11,11,s-11,11,fill='#46485a',width=2,tags='bevel')
            cv.create_line(11,s-12,s-11,s-12,fill='#0b0b15',width=2,tags='bottom')
            cv.create_rectangle(s-24,17,s-13,23,fill='#353646',outline='',tags='led')
            shortcut=KEYS[i].upper() if i<len(KEYS) else 'PAD'
            cv.create_text(14,20,text=f'{i+1:02}   {shortcut}',font=('Consolas',9,'bold'),fill='#a8a8bc',anchor='w',tags='hotkey')
            cv.create_text(s/2,s*.52,text=(row['label'] if len(row['label'])<=42 else row['label'][:39]+'...'),font=('Bahnschrift',max(10,min(14,s//10)),'bold'),fill='#dadbe9',width=s-21,justify='center',tags='label')
            cv.create_text(s/2,s-23,text=f'{row["seconds"]:.1f}s',font=('Consolas',8),fill='#818399',tags='duration')
            cv.bind('<Button-1>',lambda e,r=row:self.hit(r))
            cv.bind('<Button-3>',lambda e,r=row:self.context(e,r))
            self.padwidgets[ident]=(cv,color,None)
        self.count.config(text=f'{len(self.rows):02} PADS  /  BANK A')
        self.paint_states()
    def paint_pad(self,ident,active,flash=False):
        if ident not in self.padwidgets:return
        cv,color,old=self.padwidgets[ident]
        state=(active,flash)
        if state==old:return
        self.padwidgets[ident]=(cv,color,state)
        if active:
            cv.itemconfigure('rim',fill=shade(color,.48),outline=color,width=3)
            cv.itemconfigure('face',fill=shade(color,1.0 if flash==1 else .72) if flash else shade(color,.32),outline=color)
            cv.itemconfigure('led',fill='#ffffff' if flash else color)
            cv.itemconfigure('bevel',fill='#ffffff' if flash else color)
            cv.itemconfigure('label',fill='#111018' if flash else '#ffffff')
            cv.itemconfigure('hotkey',fill='#111018' if flash else '#f9f7fd')
            cv.itemconfigure('duration',fill='#111018' if flash else '#f9f7fd')
        else:
            cv.itemconfigure('rim',fill='#262735',outline='#3b3d50',width=2)
            cv.itemconfigure('face',fill='#20212e',outline='#2c2d3b')
            cv.itemconfigure('led',fill='#353646')
            cv.itemconfigure('bevel',fill='#46485a')
            cv.itemconfigure('label',fill='#dadbe9')
            cv.itemconfigure('hotkey',fill='#a8a8bc')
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

            self.mix.play(ident,self.buffers[ident]);self.hint.config(text='NOW PLAYING  /  '+row['label'])
        except Exception as e:
            self.pending_pad=None;self.flash_until=0;self.paint_states();messagebox.showerror('Pad',str(e))
    def stop_pads(self):
        self.mix.stop_pads();self.pending_pad=None;self.flash_until=0
        for ident in self.padwidgets:self.paint_pad(ident,False)
        self.hint.config(text='Pads stopped. Mic routing unchanged.')
    def context(self,event,row):
        m=tk.Menu(self.root,tearoff=False,bg=PANEL,fg=TEXT)
        m.add_command(label='Rename pad',command=lambda:self.rename(row))
        m.add_command(label='Remove from deck',command=lambda:self.remove(row))
        m.tk_popup(event.x_root,event.y_root)
    def rename(self,row):
        name=simpledialog.askstring('Rename pad','New label:',initialvalue=row['label'],parent=self.root)
        if name and name.strip():row['label']=name.strip()[:80];save_catalog(self.rows);self.draw()
    def remove(self,row):
        if messagebox.askyesno('Remove pad',f'Remove {row["label"]} from the deck? Audio file stays on disk.'):
            self.rows.remove(row);save_catalog(self.rows);self.draw()
    def add(self):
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
        save_catalog(self.rows);self.draw()
        self.hint.config(text='Imported audio. Each new pad is limited to 180 seconds and peak-limited.')
        if errors:messagebox.showwarning('Import issues','\n'.join(errors))
    def update_shared(self):
        # App updates only. There is no shared sound pack or remote sound import.
        self.update_btn.config(state='disabled');self.hint.config(text='Checking for Soundboard updates...')
        def worker():
            try:release=shared.check_release()
            except Exception as exc:
                detail=str(exc)
                self.root.after(0,lambda:self.finish_update(None,detail));return
            self.root.after(0,lambda:self.finish_update(release,None))
        threading.Thread(target=worker,daemon=True).start()
    def finish_update(self,release,error):
        try:
            self.hint.config(text='Update check complete. Your sound library is unchanged.')
            if release:
                version,link=release
                if messagebox.askyesno('Soundboard update',f'Soundboard {version} is available. Open the official GitHub release to download the new setup? Your personal library is preserved.'):
                    webbrowser.open(link)
            elif error:messagebox.showwarning('Update check incomplete',error)
            else:messagebox.showinfo('Soundboard updates','You are up to date. Your sound library is unchanged.')
        finally:self.update_btn.config(state='normal')
    def key(self,e):
        if isinstance(e.widget,(tk.Entry,ttk.Combobox,tk.Scale)):return
        if e.keysym=='Escape':self.stop_pads();return
        k=e.keysym.lower()
        if k in KEYS and len(k)==1:
            i=KEYS.index(k)
            if i<len(self.rows):self.hit(self.rows[i]);return 'break'
    def tick(self):
        self.paint_states()
        self.meter.coords(self.meterfill,0,0,min(90,self.mix.level*110),18)
        if self.mix.error:
            err=self.mix.error;self.disconnect();self.mix.error='';self.hint.config(text='Audio stopped: '+err)
        self.root.after(25,self.tick)
    def close(self):
        try:
            p=ROOT/'levels.json';p.write_text(json.dumps({k:getattr(self.mix,k) for k in ('mic_gain','pad_gain','master')}))
        except Exception:pass
        self.mix.stop();self.root.destroy()

if __name__=='__main__':
    import ctypes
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
        assert board.outs
        board.close();sys.exit(0)
    root.mainloop()


