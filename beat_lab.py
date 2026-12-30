"""Dark hardware-inspired Beat Lab board. State is local and playback is opt-in."""
import tkinter as tk
import copy
from tkinter import ttk,filedialog,simpledialog,messagebox
from pathlib import Path
import beat_engine

BG='#080910';CHASSIS='#10111b';PANEL='#191b28';TEXT='#f2f4ff';MUTED='#9296ad'
COLORS=('#3ce7db','#ff9b46','#bde94d','#b793ff','#ffde58','#62dfa5','#f879c7','#6aafff')

def tint(color,amount):
    return '#'+''.join(f'{max(0,min(255,int(int(color[i:i+2],16)*amount))):02x}' for i in (1,3,5))

class BeatLab:
    def __init__(self,parent,board,root_path,importer,loader):
        self.parent=parent;self.board=board;self.root=board.root
        self.engine=board.mix.beat;self.importer=importer;self.loader=loader
        self.library=beat_engine.BeatLibrary(root_path)
        self.tracks=[];self.cache={};self.samples={};self.bpm=120;self.master=.35;self.active_board=None
        self.resize_job=None;self.draft_job=None;self.closed=False;self.dirty=False;self.draft_enabled=True;self.draft_callback=None;self.size=31;self.track_width=160
        self.padwidgets={};self.headwidgets={};self.last_step=-2;self.last_play=None;self.data_error=None
        try:
            self.refresh_samples()
            data,name=self.library.load_draft()
            if data:self.tracks=data['tracks'];self.bpm=data['bpm'];self.master=data['master'];self.active_board=name
        except Exception as exc:self.data_error=str(exc)
        self.panel=tk.Frame(parent,bg=CHASSIS,highlightthickness=2,highlightbackground='#333746')
        self.panel.pack(fill='both',expand=True,padx=9,pady=8)
        title=tk.Frame(self.panel,bg=CHASSIS);title.pack(fill='x',padx=10,pady=(8,4))
        tk.Label(title,text='BEAT LAB',fg=TEXT,bg=CHASSIS,font=('Bahnschrift',19,'bold')).pack(side='left')
        tk.Label(title,text='16 STEP  /  LOCAL SEQUENCER',fg='#3ce7db',bg=CHASSIS,font=('Consolas',9,'bold')).pack(side='left',padx=12)
        self.state=tk.Label(title,text='STOPPED / LOCAL',fg=MUTED,bg=CHASSIS,font=('Consolas',10,'bold'))
        self.state.pack(side='right')
        transport=tk.Frame(self.panel,bg=PANEL,padx=7,pady=5);transport.pack(fill='x',padx=10,pady=(0,5))
        self.playbtn=self.button(transport,'PLAY  ▶',self.play,'#285e4e');self.playbtn.pack(side='left',padx=2)
        self.button(transport,'STOP  ■',self.stop,'#753243').pack(side='left',padx=2)
        tk.Label(transport,text='BPM',fg=MUTED,bg=PANEL,font=('Consolas',9,'bold')).pack(side='left',padx=(10,3))
        self.bpmvar=tk.StringVar(value=str(self.bpm))
        bpmctl=tk.Spinbox(transport,from_=beat_engine.MIN_BPM,to=beat_engine.MAX_BPM,textvariable=self.bpmvar,width=5,command=self.change_bpm,bg='#222536',fg=TEXT,buttonbackground='#383c50',insertbackground=TEXT,relief='flat',font=('Consolas',12,'bold'))
        bpmctl.pack(side='left')
        bpmctl.bind('<Return>',lambda _e:self.change_bpm())
        bpmctl.bind('<FocusOut>',lambda _e:self.change_bpm())
        tk.Label(transport,text='LAB VOL',fg=MUTED,bg=PANEL,font=('Consolas',9,'bold')).pack(side='left',padx=(10,2))
        self.masterctl=tk.Scale(transport,from_=0,to=150,orient='horizontal',length=96,showvalue=True,bg=PANEL,fg=TEXT,highlightthickness=0,troughcolor='#303346',sliderrelief='flat',command=self.change_master)
        self.masterctl.set(round(self.master*100));self.masterctl.pack(side='left')
        self.sendvar=tk.BooleanVar(value=False)
        self.sendbtn=tk.Checkbutton(transport,text='SEND TO CABLE',variable=self.sendvar,command=self.change_send,bg=PANEL,fg='#ffd66a',activebackground=PANEL,activeforeground=TEXT,selectcolor='#39313b',font=('Consolas',10,'bold'))
        self.sendbtn.pack(side='right',padx=3)
        self.meter=tk.Canvas(transport,width=64,height=12,bg='#303346',highlightthickness=0);self.meter.pack(side='right',padx=5)
        self.fill=self.meter.create_rectangle(0,0,0,12,fill='#3ce7db',outline='')
        bank=tk.Frame(self.panel,bg=PANEL,padx=7,pady=5);bank.pack(fill='x',padx=10,pady=(0,5))
        self.button(bank,'+ IMPORT SAMPLE',self.import_samples,'#34586b').pack(side='left',padx=2)
        self.button(bank,'+ TRACK',self.add_track).pack(side='left',padx=2)
        self.button(bank,'NEW BOARD',self.new_board).pack(side='left',padx=2)
        self.button(bank,'SAVE BOARD',self.save_board,'#286958').pack(side='right',padx=2)
        self.button(bank,'LOAD',self.load_board).pack(side='right',padx=2)
        self.boardvar=tk.StringVar(value=self.active_board or '')
        self.boardpicker=ttk.Combobox(bank,textvariable=self.boardvar,state='readonly',width=16,values=self.library.list_patterns())
        self.boardpicker.pack(side='right',padx=2)
        self.matrix=tk.Frame(self.panel,bg='#0a0b13',highlightthickness=1,highlightbackground='#303343')
        self.matrix.pack(fill='both',expand=True,padx=10,pady=(0,5))
        self.matrix.grid_anchor('center')
        self.matrix.bind('<Configure>',self.resize)
        self.hint=tk.Label(self.panel,text=self.data_error or 'Import your own samples / tap steps / click track name to audition / right-click to rename',fg='#ffb77d' if self.data_error else MUTED,bg=CHASSIS,font=('Consolas',9),anchor='w',wraplength=1100)
        self.hint.pack(fill='x',padx=10,pady=(0,6))
        self.draw();self.sync(mark=False)
    def button(self,parent,text,cmd,color='#292c3b',width=None):
        return tk.Button(parent,text=text,command=cmd,bg=color,fg=TEXT,activebackground='#4f5366',activeforeground=TEXT,font=('Consolas',9,'bold'),relief='flat',padx=6,pady=5,cursor='hand2',width=width or 0)
    def update_hint(self,text):
        self.hint.config(text=text)
    def refresh_samples(self):
        self.samples={r['id']:r for r in self.library.list_samples()}
    def resize(self,event):
        if self.closed:return
        w,h=event.width,event.height
        tw=max(145,min(228,w//5))
        sz=max(12,min(52,(w-tw-16*4-20)//16,(h-25-8*7)//8))
        if (sz,tw)==(self.size,self.track_width):return
        self.size=sz;self.track_width=tw
        if self.resize_job:self.root.after_cancel(self.resize_job)
        self.resize_job=self.root.after(85,self.draw)
    def draw(self):
        if self.closed:return
        if self.resize_job is not None:
            try:self.root.after_cancel(self.resize_job)
            except tk.TclError:pass
        self.resize_job=None
        for child in self.matrix.winfo_children():child.destroy()
        self.padwidgets={};self.headwidgets={}
        size=self.size;tw=self.track_width
        title=tk.Label(self.matrix,text='TRACK / LEVEL',fg=MUTED,bg='#0a0b13',font=('Consolas',9,'bold'),anchor='w')
        title.grid(row=0,column=0,sticky='ew',padx=(5,3))
        for i in range(beat_engine.STEPS):
            padx=(7,2) if i==8 else ((4,2) if i in (4,12) else 2)
            label=tk.Label(self.matrix,text=f'{i+1:02}',fg='#91adba' if i in (0,4,8,12) else '#545b72',bg='#0a0b13',font=('Consolas',8,'bold'))
            label.grid(row=0,column=i+1,padx=padx,pady=(2,0));self.headwidgets[i]=label
        for r in range(beat_engine.MAX_TRACKS):
            track=self.tracks[r] if r<len(self.tracks) else None;color=COLORS[r]
            strip=tk.Frame(self.matrix,width=tw,height=size+2,bg='#171925',highlightthickness=1,highlightbackground='#2a2c3c')
            strip.grid(row=r+1,column=0,padx=(5,3),pady=2,sticky='ew')
            strip.pack_propagate(False)
            if track:
                ident=track['id'];sample=self.samples.get(track['sample_id'],{})
                name=sample.get('label','Missing sample')
                short=name if len(name)<=14 else name[:12]+'…'
                label=tk.Button(strip,text=f'{r+1:02} {short}',command=lambda t=track:self.audition(t),bg='#262938',fg=color,activebackground=color,activeforeground='#10111b',font=('Bahnschrift',max(8,min(11,size//3)),'bold'),relief='flat',anchor='w',padx=4,pady=1,cursor='hand2')
                label.pack(side='left',expand=True,fill='both',padx=(2,0),pady=2)
                label.bind('<Button-3>',lambda e,t=track:self.track_menu(e,t))
                val=tk.Label(strip,text=f'{round(track["gain"]*100)}',bg='#171925',fg=MUTED,font=('Consolas',7))
                val.pack(side='right',padx=(1,2))
                gain=tk.Scale(strip,from_=0,to=150,orient='horizontal',length=max(32,min(68,tw//4)),width=7,sliderlength=10,showvalue=False,bg='#171925',fg=color,highlightthickness=0,troughcolor='#343647',relief='flat',command=lambda v,t=track,lab=val:self.change_gain(t,v,lab))
                gain.set(round(track['gain']*100));gain.pack(side='right')
            else:
                label=tk.Label(strip,text=f'{r+1:02}  EMPTY',fg='#565a71',bg='#171925',font=('Consolas',9,'bold'),anchor='w')
                label.pack(side='left',padx=5,fill='both')
            for step in range(beat_engine.STEPS):
                cv=tk.Canvas(self.matrix,width=size,height=size,bg='#0a0b13',highlightthickness=0,cursor='hand2' if track else 'arrow')
                padx=(7,2) if step==8 else ((4,2) if step in (4,12) else 2)
                cv.grid(row=r+1,column=step+1,padx=padx,pady=2)
                cv.create_rectangle(1,2,size-1,size-1,fill='#06070d',outline='#272a3a',width=1,tags='shadow')
                bevel=3 if size<28 else 5
                cv.create_polygon(bevel,1,size-bevel,1,size-1,bevel,size-1,size-bevel,size-bevel,size-1,bevel,size-1,1,size-bevel,1,bevel,fill='#282b3b',outline='#44495e',width=1,tags='rim')
                cv.create_rectangle(bevel+1,bevel+1,size-bevel-1,size-bevel-1,fill='#202333',outline='#292c3e',tags='face')
                cv.create_line(bevel+2,bevel+2,size-bevel-2,bevel+2,fill='#4a4f63',width=1,tags='shine')
                self.padwidgets[(r,step)]=(cv,None)
                if track:cv.bind('<Button-1>',lambda _e,t=track,i=step:self.toggle_step(t,i))
        self.last_step=-2;self.paint(force=True)
    def paint(self,force=False):
        current=self.engine.playhead if self.engine.active else -1
        if not force and current==self.last_step:return
        self.last_step=current
        for i,w in self.headwidgets.items():w.config(fg='#ffffff' if current==i else ('#91adba' if i in (0,4,8,12) else '#545b72'),bg='#327c79' if current==i else '#0a0b13')
        for (r,step),(cv,last) in self.padwidgets.items():
            track=self.tracks[r] if r<len(self.tracks) else None
            active=bool(track and track['steps'][step]);hit=bool(active and current==step)
            state=(bool(track),active,hit,current==step)
            if last==state and not force:continue
            self.padwidgets[(r,step)]=(cv,state);color=COLORS[r]
            if hit:
                cv.itemconfigure('rim',fill=color,outline='#ffffff',width=2)
                cv.itemconfigure('face',fill=color,outline='#ffffff')
                cv.itemconfigure('shine',fill='#ffffff')
            elif active:
                cv.itemconfigure('rim',fill=tint(color,.44),outline=color,width=1)
                cv.itemconfigure('face',fill=tint(color,.62),outline=color)
                cv.itemconfigure('shine',fill=color)
            else:
                cv.itemconfigure('rim',fill='#25283a' if track else '#20222e',outline='#5a617a' if current==step else '#34394d',width=1)
                cv.itemconfigure('face',fill='#282b3b' if current==step and track else ('#202333' if track else '#171925'),outline='#292c3e')
                cv.itemconfigure('shine',fill='#474c61' if track else '#303345')
    def sync(self,mark=True):
        tracks=[]
        active_ids={t['sample_id'] for t in self.tracks}
        self.cache={k:v for k,v in self.cache.items() if k in active_ids}
        for track in self.tracks:
            ident=track['sample_id']
            try:
                if ident not in self.cache:self.cache[ident]=self.loader(self.library.samples/(ident+'.wav'))
                tracks.append((track['id'],self.cache[ident],track['steps'],track['gain']))
            except Exception as exc:self.update_hint('Sample unavailable: '+str(exc))
        self.engine.configure(self.bpm,self.master,tracks)
        if mark:self.schedule_draft()
    def snapshot(self):
        return dict(schema=1,bpm=self.bpm,master=self.master,tracks=copy.deepcopy(self.tracks))
    def set_project(self,data,name=None,draft_enabled=True,draft_callback=None):
        # Called only by explicit context selection; no audio-route changes.
        if self.draft_job:
            try:self.root.after_cancel(self.draft_job)
            except tk.TclError:pass
        self.draft_job=None;self.dirty=False;self.draft_enabled=draft_enabled;self.draft_callback=draft_callback
        self.refresh_samples();self.cache={}
        self.tracks=copy.deepcopy(data['tracks']);self.bpm=data['bpm'];self.master=data['master'];self.active_board=name
        self.bpmvar.set(str(self.bpm));self.masterctl.set(round(self.master*100));self.boardvar.set(name or '')
        self.draw();self.sync(mark=False)
    def schedule_draft(self):
        if not self.draft_enabled:
            if self.draft_callback:self.draft_callback(self.snapshot())
            return
        self.dirty=True
        if self.draft_job:
            try:self.root.after_cancel(self.draft_job)
            except tk.TclError:pass
        self.draft_job=self.root.after(250,self.flush_draft)
    def flush_draft(self):
        if self.draft_job:
            try:self.root.after_cancel(self.draft_job)
            except tk.TclError:pass
        self.draft_job=None
        if not self.dirty:return
        if not self.draft_enabled:
            if self.draft_callback:self.draft_callback(self.snapshot())
            self.dirty=False;return
        try:self.library.save_draft(self.bpm,self.master,self.tracks,self.active_board);self.dirty=False
        except Exception as exc:self.update_hint('Draft not saved: '+str(exc))
    def change_bpm(self):
        try:n=int(self.bpmvar.get());n=min(beat_engine.MAX_BPM,max(beat_engine.MIN_BPM,n))
        except ValueError:n=self.bpm
        self.bpmvar.set(str(n))
        if n!=self.bpm:self.bpm=n;self.sync()
    def change_master(self,value):
        v=float(value)/100
        if v!=self.master:self.master=v;self.sync()
    def change_gain(self,track,value,label):
        v=float(value)/100;label.config(text=str(round(v*100)))
        if v!=track['gain']:track['gain']=v;self.sync()
    def toggle_step(self,track,step):
        track['steps'][step]=not track['steps'][step];self.sync();self.paint(force=True)
    def ensure_route(self):
        if self.board.route=='off' and not self.board.activate(False):return False
        if self.board.mix.live and not self.engine.send_to_cable and self.board.mix.monitor is None:
            self.board.unlock_for_edit()
            messagebox.showwarning('Local Beat Lab preview','No local listening device is active. Choose LISTEN OUT in Soundboard then restart Live Mic, or use Preview. Beat Lab has not played into the virtual microphone.')
            return False
        return True
    def play(self):
        self.change_bpm()
        if self.engine.active:return
        if not any(any(t['steps']) for t in self.tracks):
            self.update_hint('Add a sample and activate at least one step first.');return
        if not self.ensure_route():return
        self.sync(mark=False);self.engine.play()
        self.update_hint('Playing / sample-clock timing / switching tabs will not stop this board')
    def stop(self):
        self.engine.stop();self.update_hint('Stopped. Sample files and board retained.')
    def audition(self,track):
        if not self.ensure_route():return
        self.sync(mark=False);self.engine.audition(track['id'])
        self.update_hint('Auditioning '+self.samples.get(track['sample_id'],{}).get('label','sample'))
    def change_send(self):
        enabled=self.sendvar.get()
        if enabled:
            if not self.board.mix.live:
                self.sendvar.set(False);self.update_hint('Start Live Mic in Soundboard before enabling SEND TO CABLE.');return
            self.board.unlock_for_edit()
            if not messagebox.askyesno('Send Beat Lab to virtual mic?', 'This mixes your beat into the live virtual microphone, along with your voice and pads. Enable this only when you want others to hear it. Continue?'):
                self.sendvar.set(False);return
        self.engine.set_send(enabled)
        self.update_hint('Beat routed to cable + local monitor' if enabled else 'Beat local only; nothing from Beat Lab is sent to cable')
    def import_samples(self):
        if not self.board.unlock_for_edit():return
        paths=filedialog.askopenfilenames(title='Import your own Beat Lab samples',filetypes=[('Audio','*.wav *.mp3 *.ogg *.flac *.m4a *.aac *.opus'),('All files','*.*')])
        errors=[]
        for p in paths:
            trim=simpledialog.askstring('Trim sample','Start and end seconds, separated by comma (maximum 15 seconds).',initialvalue='0,15',parent=self.root)
            if trim is None:continue
            try:
                start,end=[float(v.strip()) for v in trim.split(',')]
                row=self.library.add_sample(Path(p),start,end,self.importer)
                self.samples[row['id']]=row
                if len(self.tracks)<beat_engine.MAX_TRACKS:self.tracks.append(self.library.new_track(row['id']))
            except Exception as exc:errors.append(f'{Path(p).name}: {exc}')
        self.draw();self.sync()
        self.update_hint(f'{len(self.samples)} local samples / {len(self.tracks)}/8 tracks. Tap steps to build your beat.')
        if errors:messagebox.showwarning('Import issues','\n'.join(errors))
    def add_track(self):
        if not self.board.unlock_for_edit():return
        if len(self.tracks)>=beat_engine.MAX_TRACKS:self.update_hint('Eight-track board is full. Remove a track to add another.');return
        if not self.samples:self.import_samples();return
        dlg=tk.Toplevel(self.root);dlg.title('Add a sample track');dlg.transient(self.root);dlg.configure(bg=PANEL,padx=14,pady=14)
        values={f'{r["label"]} [{ident[-6:]}]':ident for ident,r in self.samples.items()}
        variable=tk.StringVar(value=next(iter(values)))
        combo=ttk.Combobox(dlg,values=list(values),state='readonly',textvariable=variable,width=36);combo.pack(pady=5)
        def choose():
            ident=values.get(variable.get())
            if ident:self.tracks.append(self.library.new_track(ident));self.draw();self.sync();dlg.destroy()
        self.button(dlg,'ADD TRACK',choose,'#286958').pack(pady=5)
        dlg.update_idletasks();dlg.grab_set();combo.focus_set();self.root.wait_window(dlg)
    def track_menu(self,event,track):
        self.board.unlock_for_edit()
        m=tk.Menu(self.root,tearoff=False,bg=PANEL,fg=TEXT)
        m.add_command(label='Rename sample',command=lambda:self.rename_sample(track))
        m.add_command(label='Remove track (keep sample)',command=lambda:self.remove_track(track))
        m.tk_popup(event.x_root,event.y_root)
    def rename_sample(self,track):
        if not self.board.unlock_for_edit():return
        old=self.samples.get(track['sample_id'],{}).get('label','')
        name=simpledialog.askstring('Rename sample','Sample label:',initialvalue=old,parent=self.root)
        if name and name.strip():
            try:self.samples[track['sample_id']]=self.library.rename_sample(track['sample_id'],name);self.draw()
            except Exception as exc:messagebox.showerror('Rename failed',str(exc))
    def remove_track(self,track):
        self.tracks.remove(track);self.draw();self.sync()
        self.update_hint('Track removed. Imported sample remains in the library.')
    def save_board(self):
        if not self.board.unlock_for_edit():return
        name=simpledialog.askstring('Save board','Name this board:',initialvalue=self.active_board or '',parent=self.root)
        if not name:return
        try:
            name=name.strip();path=self.library.pattern_path(name)
            if path.exists() and not messagebox.askyesno('Replace board?',f'Replace saved board "{name}"?'):return
            self.library.save_pattern(name,self.bpm,self.master,self.tracks)
            self.active_board=name;self.boardvar.set(name);self.boardpicker['values']=self.library.list_patterns()
            self.dirty=True;self.flush_draft();self.update_hint('Saved board: '+name)
        except Exception as exc:messagebox.showerror('Save failed',str(exc))
    def load_board(self):
        if not self.board.unlock_for_edit():return
        name=self.boardvar.get()
        if not name:self.update_hint('Select a saved board first.');return
        if self.tracks and not messagebox.askyesno('Load board?',f'Load "{name}" and replace the current working draft? Save your current board first if you want to keep it by name.') :return
        try:
            data=self.library.load_pattern(name);self.engine.stop()
            self.tracks=data['tracks'];self.bpm=data['bpm'];self.master=data['master'];self.active_board=name
            self.bpmvar.set(str(self.bpm));self.masterctl.set(round(self.master*100))
            self.draw();self.sync();self.update_hint('Loaded board: '+name)
        except Exception as exc:messagebox.showerror('Load failed',str(exc))
    def new_board(self):
        if not self.board.unlock_for_edit():return
        if self.tracks and not messagebox.askyesno('New board?','Replace the working draft with an empty board? Saved boards and imported samples remain.'):return
        self.engine.stop();self.tracks=[];self.active_board=None;self.bpm=120;self.master=.35
        self.bpmvar.set('120');self.masterctl.set(35);self.boardvar.set('')
        self.draw();self.sync();self.update_hint('New empty board / imported samples are retained')
    def tick(self):
        if self.closed:return
        self.paint()
        playing=self.engine.active
        if playing!=self.last_play:
            self.playbtn.config(text='PLAYING' if playing else 'PLAY  ▶',bg='#3c8c74' if playing else '#285e4e')
            self.last_play=playing
        if self.sendvar.get()!=self.engine.send_to_cable:self.sendvar.set(self.engine.send_to_cable)
        route='CABLE + LOCAL' if self.engine.send_to_cable else 'LOCAL'
        self.state.config(text=('PLAYING' if playing else 'STOPPED')+' / '+route,fg='#40e3c0' if playing else MUTED)
        self.meter.coords(self.fill,0,0,min(64,self.engine.level*78),12)
    def close(self):
        self.closed=True
        if self.resize_job:
            try:self.root.after_cancel(self.resize_job)
            except tk.TclError:pass
        self.flush_draft()
