"""Hardware-style performance grid with a nested editable Sample Lab per square."""
import copy,time,math
import tkinter as tk
from tkinter import ttk,filedialog,simpledialog,messagebox
from pathlib import Path
import beat_lab as bl
import beat_engine as be
import performance_engine as pe

BG=bl.BG;CHASSIS=bl.CHASSIS;PANEL=bl.PANEL;TEXT=bl.TEXT;MUTED=bl.MUTED;COLORS=bl.COLORS; tint=bl.tint

class Dial(tk.Frame):
    def __init__(self,parent,label,lo,hi,step,default,fmt,changed):
        super().__init__(parent,bg=PANEL,padx=2,pady=3)
        self.lo=lo;self.hi=hi;self.step=step;self.default=default;self.value=default;self.fmt=fmt;self.changed=changed
        tk.Label(self,text=label,fg=MUTED,bg=PANEL,font=('Consolas',8,'bold')).pack()
        self.cv=tk.Canvas(self,width=48,height=48,bg=PANEL,highlightthickness=0,cursor='hand2',takefocus=True)
        self.cv.pack()
        self.cv.create_arc(4,4,44,44,start=225,extent=-270,style='arc',outline='#41485a',width=3)
        self.arc=self.cv.create_arc(4,4,44,44,start=225,extent=0,style='arc',outline='#3ce7db',width=3)
        self.cv.create_oval(9,9,39,39,fill='#282c3c',outline='#4a5062',width=2)
        self.needle=self.cv.create_line(24,24,24,11,fill='#d7e9ed',width=3)
        self.readout=tk.Label(self,text='',fg=TEXT,bg=PANEL,font=('Consolas',8,'bold'));self.readout.pack()
        self.cv.bind('<Button-1>',self.press);self.cv.bind('<B1-Motion>',self.drag)
        self.cv.bind('<MouseWheel>',lambda e:self.adjust(self.step if e.delta>0 else -self.step))
        self.cv.bind('<Up>',lambda _e:self.adjust(self.step));self.cv.bind('<Down>',lambda _e:self.adjust(-self.step))
        self.cv.bind('<Double-Button-1>',lambda _e:self.set_value(self.default,True))
        self.set_value(default)
    def set_value(self,v,notify=False):
        self.value=min(self.hi,max(self.lo,round(float(v)/self.step)*self.step))
        u=(self.value-self.lo)/(self.hi-self.lo);angle=math.radians(225-270*u)
        self.cv.itemconfig(self.arc,extent=-270*u)
        self.cv.coords(self.needle,24,24,24+13*math.cos(angle),24-13*math.sin(angle))
        self.readout.config(text=self.fmt(self.value))
        if notify:self.changed(self.value)
    def press(self,e):
        self.cv.focus_set();self.start_y=e.y_root;self.start_value=self.value
    def drag(self,e):
        self.set_value(self.start_value+(self.start_y-e.y_root)*(self.hi-self.lo)/120,True)
    def adjust(self,delta):
        self.set_value(self.value+delta,True);return 'break'

class PerformanceLab:
    def __init__(self,parent,board,root_path,importer,loader):
        self.parent=parent;self.board=board;self.root=board.root;self.engine=board.mix.beat
        self.loader=loader;self.importer=importer
        self.closed=False;self.context_slot=None;self.draft_job=None;self.resize_job=None
        self.selected=0;self.size=34;self.master=pe.DEFAULT_MASTER;self.slots=pe.PerformanceLibrary.empty_slots()
        self.active_board=None;self.cache={};self.dirty=False;self.widgets={};self.pending=None;self.flash_until=0.;self.flash_seq=0
        self.subtabs=ttk.Notebook(parent);self.subtabs.pack(fill='both',expand=True,padx=5,pady=4)
        self.gridpage=tk.Frame(self.subtabs,bg=BG);self.editorpage=tk.Frame(self.subtabs,bg=BG)
        self.subtabs.add(self.gridpage,text='PERFORMANCE GRID');self.subtabs.add(self.editorpage,text='SAMPLE LAB')
        context=tk.Frame(self.editorpage,bg=PANEL,padx=6,pady=3);context.pack(fill='x',padx=9,pady=(4,0))
        self.context_label=tk.Label(context,text='STANDALONE SEQUENCER',fg='#3ce7db',bg=PANEL,font=('Consolas',10,'bold'));self.context_label.pack(side='left')
        self.button(context,'BACK TO GRID',self.back_grid).pack(side='right',padx=2)
        self.button(context,'STANDALONE',self.open_standalone).pack(side='right',padx=2)
        self.sealbtn=self.button(context,'SEAL / SAVE TO PAD',self.seal,'#286958');self.sealbtn.pack(side='right',padx=2);self.sealbtn.config(state='disabled')
        self.editor=bl.BeatLab(self.editorpage,board,root_path,importer,loader)
        self.library=pe.PerformanceLibrary(self.editor.library)
        self.standalone_state=(self.editor.snapshot(),self.editor.active_board)
        self.data_error=None
        try:
            draft=self.library.load_draft()
            if draft:self.slots=draft['slots'];self.master=draft['master'];self.active_board=draft['active_board']
        except Exception as exc:self.data_error=str(exc)
        self.engine.set_performance_master(self.master)
        panel=tk.Frame(self.gridpage,bg=CHASSIS,highlightthickness=2,highlightbackground='#333746');panel.pack(fill='both',expand=True,padx=8,pady=6)
        title=tk.Frame(panel,bg=CHASSIS);title.pack(fill='x',padx=10,pady=(6,3))
        tk.Label(title,text='BEAT LAB / PERFORMANCE',fg=TEXT,bg=CHASSIS,font=('Bahnschrift',18,'bold')).pack(side='left')
        self.route_label=tk.Label(title,text='LOCAL ONLY',fg='#3ce7db',bg=CHASSIS,font=('Consolas',10,'bold'));self.route_label.pack(side='right')
        actions=tk.Frame(panel,bg=PANEL,padx=5,pady=4);actions.pack(fill='x',padx=9,pady=2)
        for label,fn,color in [('IMPORT TO PAD',self.import_pad,'#34586b'),('ASSIGN',self.assign_pad,'#34586b'),('EDIT / BUILD',self.open_selected,'#286958'),('LOAD ORIGINAL KIT',self.load_kit,'#34586b'),('STOP PADS',self.stop_pads,'#753243')]:
            self.button(actions,label,fn,color).pack(side='left',padx=2)
        self.sendvar=tk.BooleanVar(value=False)
        tk.Checkbutton(actions,text='SEND TO CABLE',variable=self.sendvar,command=self.change_send,bg=PANEL,fg='#ffda69',activebackground=PANEL,activeforeground=TEXT,selectcolor='#39313b',font=('Consolas',9,'bold')).pack(side='right',padx=2)
        banks=tk.Frame(panel,bg=PANEL,padx=5,pady=4);banks.pack(fill='x',padx=9,pady=(2,4))
        for label,fn in [('NEW GRID',self.new_grid),('RENAME PAD',self.rename_pad),('CLEAR PAD',self.clear_pad)]:
            self.button(banks,label,fn).pack(side='left',padx=2)
        self.button(banks,'SAVE PAD BOARD',self.save_board,'#286958').pack(side='right',padx=2)
        self.button(banks,'LOAD',self.load_board).pack(side='right',padx=2)
        self.namevar=tk.StringVar(value=self.active_board or '')
        self.picker=ttk.Combobox(banks,textvariable=self.namevar,state='readonly',width=15,values=self.library.list_boards());self.picker.pack(side='right',padx=2)
        body=tk.Frame(panel,bg='#0a0b13');body.pack(fill='both',expand=True,padx=9,pady=3)
        rail=tk.Frame(body,bg=PANEL,width=166,highlightthickness=1,highlightbackground='#303343');rail.pack(side='right',fill='y',padx=(5,0))
        rail.pack_propagate(False)
        self.selected_info=tk.Label(rail,text='',fg=TEXT,bg=PANEL,font=('Consolas',9,'bold'),wraplength=150,justify='left',anchor='w')
        self.selected_info.pack(fill='x',padx=5,pady=(5,1))
        knobs=tk.Frame(rail,bg=PANEL);knobs.pack(fill='x')
        self.knobs={}
        defs=[('gain','GAIN',0,1.5,.05,1.,lambda v:f'{v*100:.0f}%'),('pitch','PITCH',-12,12,1,0,lambda v:f'{v:+.0f} st'),('lowpass','LOW PASS',400,20000,100,20000,lambda v:f'{v/1000:.1f}k'),('decay','DECAY',5,100,5,100,lambda v:f'{v:.0f}%')]
        for i,(key,label,lo,hi,step,default,fmt) in enumerate(defs):
            d=Dial(knobs,label,lo,hi,step,default,fmt,lambda v,k=key:self.change_knob(k,v));d.grid(row=i//2,column=i%2,sticky='ew');self.knobs[key]=d
        knobs.columnconfigure(0,weight=1);knobs.columnconfigure(1,weight=1)
        tk.Label(rail,text='GRID VOL',fg=MUTED,bg=PANEL,font=('Consolas',8,'bold')).pack(anchor='w',padx=6,pady=(2,0))
        self.master_scale=tk.Scale(rail,from_=0,to=150,length=140,orient='horizontal',showvalue=True,bg=PANEL,fg=TEXT,highlightthickness=0,troughcolor='#343647',sliderrelief='flat',command=self.change_master)
        self.master_scale.set(round(self.master*100));self.master_scale.pack()
        self.grid=tk.Frame(body,bg='#090b13');self.grid.pack(side='left',fill='both',expand=True)
        self.grid.grid_anchor('center');self.grid.bind('<Configure>',self.resize)
        self.hint=tk.Label(panel,text=self.data_error or 'Select an empty square; import or assign a sample. Edit / Build opens its nested Sample Lab.',fg=MUTED,bg=CHASSIS,font=('Consolas',9),anchor='w',wraplength=1100)
        self.hint.pack(fill='x',padx=9,pady=(1,5))
        self.draw();self.show_selected()
    def __getattr__(self,name):
        # Preserve existing Beat Lab sequencer interface for deck controls/tests.
        editor=self.__dict__.get('editor')
        if editor is None:raise AttributeError(name)
        return getattr(editor,name)
    def button(self,parent,text,cmd,color='#292c3b'):
        return tk.Button(parent,text=text,command=cmd,bg=color,fg=TEXT,activebackground='#50566a',activeforeground=TEXT,font=('Consolas',8,'bold'),relief='flat',padx=6,pady=5,cursor='hand2')
    def show(self,text):self.hint.config(text=text)
    def unlock(self):return self.board.unlock_for_edit()
    def resize(self,e):
        if self.closed or e.width<80 or e.height<80:return
        size=max(16,min(82,(e.width-8*4-6)//8,(e.height-8*4-6)//8))
        if size==self.size:return
        self.size=size
        if self.resize_job:
            try:self.root.after_cancel(self.resize_job)
            except tk.TclError:pass
        self.resize_job=self.root.after(85,self.draw)
    def draw(self):
        if self.closed:return
        if self.resize_job:
            try:self.root.after_cancel(self.resize_job)
            except tk.TclError:pass
        self.resize_job=None
        for child in self.grid.winfo_children():child.destroy()
        self.widgets={};s=self.size;b=max(2,s//12)
        for i,slot in enumerate(self.slots):
            cv=tk.Canvas(self.grid,width=s,height=s,bg='#090b13',highlightthickness=0,cursor='hand2')
            cv.grid(row=i//8,column=i%8,padx=2,pady=2)
            cv.create_rectangle(1,2,s-1,s-1,fill='#04050a',outline='#272a3a',width=1,tags='shadow')
            cv.create_polygon(b,1,s-b,1,s-1,b,s-1,s-b,s-b,s-1,b,s-1,1,s-b,1,b,fill='#282b3b',outline='#44495e',tags='rim')
            cv.create_rectangle(b+1,b+1,s-b-1,s-b-2,fill='#202333',outline='#292c3e',tags='face')
            cv.create_line(b+2,b+2,s-b-2,b+2,fill='#4a4f63',tags='shine')
            if s>=34:
                cv.create_text(b+3,b+6,text=f'{i+1:02}',anchor='w',fill=MUTED,font=('Consolas',7,'bold'),tags='num')
                label=(slot['label'] if slot else '—');chars=max(3,(s-5)//5)
                if len(label)>chars:label=label[:chars-1]+'…'
                cv.create_text(s/2,s*.54,text=label,font=('Bahnschrift',max(7,min(11,s//7)),'bold'),fill=TEXT,tags='label')
                if s>=52 and slot:cv.create_text(s/2,s-b-6,text=('DRAFT' if slot['dirty'] else 'NESTED' if slot['kind']=='nested' else 'SAMPLE'),font=('Consolas',7),fill=MUTED,tags='type')
            else:cv.create_text(s/2,s/2,text=f'{i+1:02}',font=('Consolas',7,'bold'),fill=MUTED,tags='label')
            cv.bind('<Button-1>',lambda _e,j=i:self.click(j))
            cv.bind('<Button-3>',lambda e,j=i:self.menu(e,j))
            cv.bind('<Enter>',lambda _e,j=i:self.hover(j))
            self.widgets[i]=(cv,None)
        self.paint()
    def paint(self):
        active=set(self.engine.performance_active)
        now=time.monotonic()
        if self.pending is not None:
            if now<self.flash_until:active.add(self.pending)
            else:self.pending=None
        for i,(cv,previous) in self.widgets.items():
            slot=self.slots[i];lit=i in active;selected=i==self.selected;flash=lit and i==self.pending and now<self.flash_until
            state=(bool(slot),lit,selected,self.flash_seq if flash else 0)
            if state==previous:continue
            self.widgets[i]=(cv,state);color=COLORS[i//8]
            if lit:
                cv.itemconfigure('rim',fill=tint(color,.60),outline='#ffffff' if selected or flash else color,width=2)
                cv.itemconfigure('face',fill=tint(color,1. if self.flash_seq%2 else .82) if flash else tint(color,.68),outline=color)
                for tag in ('num','label','type'):cv.itemconfigure(tag,fill='#10111b')
                cv.itemconfigure('shine',fill='#ffffff' if flash else color)
            else:
                cv.itemconfigure('rim',fill='#262937' if slot else '#20222e',outline=color if selected else '#34394d',width=2 if selected else 1)
                cv.itemconfigure('face',fill=tint(color,.20) if slot else '#171925',outline='#292c3e')
                cv.itemconfigure('shine',fill=tint(color,.50) if slot else '#303345')
                cv.itemconfigure('label',fill=TEXT if slot else '#555b70')
                cv.itemconfigure('num',fill=MUTED);cv.itemconfigure('type',fill=MUTED)
    def hover(self,index):
        s=self.slots[index]
        if s:self.show(f'PAD {index+1:02} / {s["label"]} / '+('nested draft needs seal' if s['dirty'] else s['kind']))
    def select(self,index):
        self.selected=index;self.show_selected();self.paint()
    def show_selected(self):
        slot=self.slots[self.selected]
        self.selected_info.config(text=f'PAD {self.selected+1:02} / '+(slot['label'] if slot else 'EMPTY'))
        for name,dial in self.knobs.items():dial.set_value((slot or {}).get('knobs',pe.DEFAULT_KNOBS)[name])
    def click(self,index):
        self.select(index)
        if self.slots[index]:self.launch(index)
    def menu(self,event,index):
        self.select(index);self.unlock()
        m=tk.Menu(self.root,tearoff=False,bg=PANEL,fg=TEXT)
        for label,fn in [('Import to pad',self.import_pad),('Assign library sample',self.assign_pad),('Edit / Build nested sample',self.open_selected),('Rename pad',self.rename_pad),('Clear pad (keep files)',self.clear_pad)]:
            m.add_command(label=label,command=fn)
        m.tk_popup(event.x_root,event.y_root)
    def change_knob(self,key,value):
        slot=self.slots[self.selected]
        if slot is None:self.show('Assign a sample or build a nested pad before changing knobs.');self.show_selected();return
        slot['knobs'][key]=value
        if key!='gain':self.cache.pop(self.selected,None)
        self.schedule_draft();self.show(f'PAD {self.selected+1:02} / {key} applied on next trigger')
    def change_master(self,value):
        v=float(value)/100
        if v==self.master:return
        self.master=v;self.engine.set_performance_master(v);self.schedule_draft()
    def set_slot(self,index,slot):
        self.slots[index]=slot;self.cache.pop(index,None);self.schedule_draft();self.draw();self.show_selected()
    def launch(self,index):
        slot=self.slots[index]
        try:
            path=self.library.source_path(slot)
            if not path.is_file():raise ValueError('No playable sample; build and seal this pad first.')
            if not self.editor.ensure_route():return
            cached=self.cache.get(index);signature=(str(path),slot['knobs']['pitch'],slot['knobs']['lowpass'],slot['knobs']['decay'])
            if not cached or cached[0]!=signature:
                arr=pe.process_sample(self.loader(path),slot['knobs']);self.cache[index]=(signature,arr)
                while sum(a.nbytes for _,a in self.cache.values())>48*1024*1024 and len(self.cache)>1:
                    old=next(k for k in self.cache if k!=index);self.cache.pop(old)
            self.engine.performance_play(index,self.cache[index][1],slot['knobs']['gain'])
            self.pending=index;self.flash_until=time.monotonic()+.16;self.flash_seq+=1
            self.paint();self.show(f'PLAY / PAD {index+1:02} / {slot["label"]}')
        except Exception as exc:self.show(str(exc))
    def stop_pads(self):
        self.engine.stop_performance();self.pending=None;self.show('Performance pads stopped. Sequencer and audio route unchanged.');self.paint()
    def change_send(self):
        self.editor.sendvar.set(self.sendvar.get());self.editor.change_send();self.sendvar.set(self.engine.send_to_cable)
        self.show('Beat Lab sent to cable + local monitor' if self.engine.send_to_cable else 'Beat Lab local only')
    def confirm_replace(self):
        if self.slots[self.selected] is None:return True
        if not messagebox.askyesno('Replace pad?','Replace this square assignment? Existing source files and saved grids stay available.'):return False
        if self.context_slot==self.selected:return self.return_standalone()
        return True
    def import_pad(self):
        if not self.unlock() or not self.confirm_replace():return
        path=filedialog.askopenfilename(title='Import your own sample to this square',filetypes=[('Audio','*.wav *.mp3 *.ogg *.flac *.m4a *.aac *.opus'),('All files','*.*')])
        if not path:return
        trim=simpledialog.askstring('Trim sample','Start,end seconds (maximum 15 seconds):',initialvalue='0,15',parent=self.root)
        if trim is None:return
        try:
            start,end=[float(v.strip()) for v in trim.split(',')]
            row=self.editor.library.add_sample(path,start,end,self.importer);self.editor.refresh_samples()
            self.set_slot(self.selected,self.library.sample_slot(row));self.show('Imported to selected square: '+row['label'])
        except Exception as exc:messagebox.showerror('Import failed',str(exc))
    def assign_pad(self):
        if not self.unlock() or not self.confirm_replace():return
        self.editor.refresh_samples()
        if not self.editor.samples:self.import_pad();return
        dlg=tk.Toplevel(self.root);dlg.title('Assign local sample');dlg.transient(self.root);dlg.configure(bg=PANEL,padx=14,pady=12)
        values={f'{r["label"]} [{ident[-6:]}]':r for ident,r in self.editor.samples.items()}
        variable=tk.StringVar(value=next(iter(values)));combo=ttk.Combobox(dlg,textvariable=variable,values=list(values),state='readonly',width=38);combo.pack(pady=5)
        def choose():
            r=values.get(variable.get())
            if r:self.set_slot(self.selected,self.library.sample_slot(r));dlg.destroy()
        self.button(dlg,'ASSIGN TO PAD',choose,'#286958').pack(pady=4)
        dlg.update_idletasks();dlg.grab_set();combo.focus_set();self.root.wait_window(dlg)
    def load_kit(self):
        if not self.unlock():return
        if not messagebox.askyesno('Load original drum kit?', 'Generate eight original local drum hits (kick, snare, clap, closed/open hats, tom, rim, shaker) and fill empty squares only? Nothing is played or uploaded.'):return
        try:
            rows=self.library.load_original_kit();self.editor.refresh_samples()
            used={s.get('sample_id') for s in self.slots if s}
            added=0
            for r in rows:
                if r['id'] in used:continue
                try:i=self.slots.index(None)
                except ValueError:break
                self.slots[i]=self.library.sample_slot(r);added+=1
            self.schedule_draft();self.draw();self.show_selected();self.show(f'Original kit ready / {added} empty pads filled / no recorded sources')
        except Exception as exc:messagebox.showerror('Kit failed',str(exc))
    def rename_pad(self):
        if not self.unlock():return
        slot=self.slots[self.selected]
        if not slot:return
        name=simpledialog.askstring('Rename pad','Pad label:',initialvalue=slot['label'],parent=self.root)
        if name and name.strip():slot['label']=name.strip()[:80];self.schedule_draft();self.draw();self.show_selected()
    def clear_pad(self):
        if not self.unlock() or not self.slots[self.selected]:return
        if messagebox.askyesno('Clear square?', 'Remove this pad assignment? All source samples and saved boards remain.'):
            if self.context_slot==self.selected and not self.return_standalone():return
            self.set_slot(self.selected,None)
    def can_switch_context(self):
        if not self.engine.active:return True
        if not messagebox.askyesno('Switch sequencer project?', 'Stop the currently playing sequencer so another board can be opened? Performance pad voices and audio routing stay independent.'):return False
        self.engine.stop();return True
    def open_selected(self):self.open_editor(self.selected)
    def open_editor(self,index):
        if not self.unlock():return
        if self.context_slot==index:self.subtabs.select(self.editorpage);return
        if not self.can_switch_context():return
        if self.context_slot is None:
            self.editor.flush_draft();self.standalone_state=(self.editor.snapshot(),self.editor.active_board)
        try:
            slot=self.slots[index]
            project=self.library.new_nested(slot)
            if slot is None:slot=dict(kind='nested',label=f'Pad {index+1:02}',sample_id=None,bounce_id=None,project=project,dirty=True,knobs=pe.safe_knobs())
            elif slot.get('project') is None:slot['project']=project;slot['dirty']=True
            self.slots[index]=slot;self.context_slot=index
            self.editor.set_project(project,None,draft_enabled=False,draft_callback=self.nested_changed)
            self.context_label.config(text=f'EDITING PAD {index+1:02} / {slot["label"][:24]}')
            self.sealbtn.config(state='normal');self.schedule_draft();self.draw();self.subtabs.select(self.editorpage)
        except Exception as exc:messagebox.showerror('Open nested pad failed',str(exc))
    def nested_changed(self,project):
        if self.context_slot is None:return
        slot=self.slots[self.context_slot]
        if slot:
            if slot.get('project')!=project:slot['project']=project;slot['dirty']=True;self.schedule_draft()
    def return_standalone(self):
        if self.context_slot is None:return True
        if not self.can_switch_context():return False
        data,name=self.standalone_state
        self.context_slot=None;self.editor.set_project(data,name,draft_enabled=True)
        self.context_label.config(text='STANDALONE SEQUENCER');self.sealbtn.config(state='disabled');return True
    def open_standalone(self):
        if self.return_standalone():self.subtabs.select(self.editorpage)
    def back_grid(self):
        self.draw();self.show_selected();self.subtabs.select(self.gridpage)
    def seal(self):
        if self.context_slot is None:return
        try:
            index=self.context_slot;project=self.editor.snapshot()
            slot=self.library.seal(self.slots[index],project,self.loader)
            self.set_slot(index,slot);self.select(index);self.editor.update_hint(f'Sealed one full 16-step measure to PAD {index+1:02}. Sources retained. Use Back to Grid to play it.')
        except Exception as exc:messagebox.showerror('Seal failed',str(exc))
    def schedule_draft(self):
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
        if self.dirty:
            try:self.library.save_draft(self.slots,self.master,self.active_board);self.dirty=False
            except Exception as exc:self.show('Grid draft not saved: '+str(exc))
    def save_board(self):
        if not self.unlock():return
        name=simpledialog.askstring('Save performance grid','Name this 64-square grid:',initialvalue=self.active_board or '',parent=self.root)
        if not name:return
        try:
            name=name.strip();path=self.library.board_path(name)
            if path.exists() and not messagebox.askyesno('Replace grid?',f'Replace saved grid "{name}"?'):return
            self.library.save_board(name,self.slots,self.master);self.active_board=name
            self.namevar.set(name);self.picker['values']=self.library.list_boards();self.schedule_draft();self.flush_draft();self.show('Saved performance grid: '+name)
        except Exception as exc:messagebox.showerror('Save grid failed',str(exc))
    def load_board(self):
        if not self.unlock():return
        name=self.namevar.get()
        if not name:return
        if any(self.slots) and not messagebox.askyesno('Load grid?',f'Replace the working performance draft with "{name}"? Saved grids and source files remain.'):return
        if self.context_slot is not None and not self.return_standalone():return
        try:
            data=self.library.load_board(name);self.engine.stop_performance()
            self.slots=data['slots'];self.master=data['master'];self.active_board=name;self.cache={}
            self.engine.set_performance_master(self.master);self.master_scale.set(round(self.master*100))
            self.schedule_draft();self.draw();self.show_selected();self.show('Loaded performance grid: '+name)
        except Exception as exc:messagebox.showerror('Load grid failed',str(exc))
    def new_grid(self):
        if not self.unlock():return
        if any(self.slots) and not messagebox.askyesno('New performance grid?', 'Clear the working grid? Named saved grids, samples and bounces stay on disk.'):return
        if self.context_slot is not None and not self.return_standalone():return
        self.engine.stop_performance();self.slots=self.library.empty_slots();self.cache={};self.active_board=None
        self.namevar.set('');self.schedule_draft();self.draw();self.show_selected()
    def tick(self):
        if self.closed:return
        self.editor.tick();self.paint()
        if self.sendvar.get()!=self.engine.send_to_cable:self.sendvar.set(self.engine.send_to_cable)
        self.route_label.config(text='CABLE + LOCAL' if self.engine.send_to_cable else 'LOCAL ONLY')
    def stop(self):
        self.editor.stop();self.stop_pads()
    def close(self):
        self.closed=True
        if self.resize_job:
            try:self.root.after_cancel(self.resize_job)
            except tk.TclError:pass
        self.editor.close();self.flush_draft()
