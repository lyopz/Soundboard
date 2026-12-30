import os,tempfile,json,io,wave,zipfile,hashlib,queue,time
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import numpy as np
with tempfile.TemporaryDirectory() as temp:
    os.environ['SOUNDBOARD_DATA']=temp
    import deck,shared,updater,hotkeys,tkinter as tk
    class FakeAPI:
        def __init__(self,blocked=()):
            self.registered={};self.removed=[];self.attempts=[];self.blocked=set(blocked);self.msgs=queue.Queue()
        def register(self,ident,mods,vk):
            self.attempts.append((ident,mods,vk))
            if vk in self.blocked:return False
            self.registered[ident]=(mods,vk);return True
        def unregister(self,ident):
            self.removed.append(ident);self.registered.pop(ident,None);return True
        def peek(self):
            try:return self.msgs.get_nowait()
            except queue.Empty:return None
    assert hotkeys.key_spec('Ctrl+Alt+F11')==(hotkeys.MOD_NOREPEAT|3,122)
    assert hotkeys.prohibited('F12') and hotkeys.prohibited('Alt+F4') and hotkeys.prohibited(hotkeys.EMERGENCY)
    fail=FakeAPI(blocked=(122,));hm=hotkeys.GlobalHotkeys(lambda:fail)
    result=hm.start([('A','one')]);assert not result['ok'] and not fail.registered and len(fail.attempts)==1
    fake=FakeAPI(blocked=(ord('B'),));hm=hotkeys.GlobalHotkeys(lambda:fake)
    result=hm.start([('A','one'),('B','two'),('F12','bad'),('Alt+F4','bad2'),(hotkeys.EMERGENCY,'bad3')])
    assert result['ok'] and result['registered']=={'A':'one'} and len(result['skipped'])==4
    assert len(fake.registered)==2 and all(v[0]&hotkeys.MOD_NOREPEAT for v in fake.registered.values())
    pad_id=next(i for i in fake.registered if i!=hotkeys.EMERGENCY_ID);fake.msgs.put(pad_id)
    time.sleep(.04);assert ('pad','one') in list(hm.drain())
    fake.msgs.put(hotkeys.EMERGENCY_ID);hm.thread.join(1)
    assert not hm.active and not fake.registered and ('unlock',None) in list(hm.drain())
    assert hm.stop()
    # Clean installation is completely empty.
    assert deck.load_catalog()==[] and not list(deck.CLIPS.iterdir())
    n=deck.RATE*2
    x=np.random.default_rng(42).normal(0,.08,n).astype(np.float32)
    def wav_bytes(x,ch=1):
        b=io.BytesIO()
        with wave.open(b,'wb') as w:w.setnchannels(ch);w.setsampwidth(2);w.setframerate(deck.RATE);w.writeframes((np.clip(x,-1,1)*32767).astype('<i2').tobytes())
        return b.getvalue()
    sample=wav_bytes(x)
    root=tk.Tk();root.withdraw();b=deck.Board(root);root.update();assert len(b.padwidgets)==0
    with patch.object(deck.messagebox,'showinfo'),patch.object(deck.messagebox,'askyesno',return_value=False):
        b.finish_update(None,None)
        b.finish_update(dict(version='v1.0.11',page='https://github.com/lyopz/Soundboard/releases/tag/v1.0.11',asset=None),None)
    assert deck.load_catalog()==[];b.close()
    def point(name):
        deck.ROOT=Path(temp)/name;deck.ROOT.mkdir()
        deck.CLIPS=deck.ROOT/'clips';deck.CLIPS.mkdir()
        deck.CATALOG=deck.ROOT/'catalog.json'
    point('old-27-plus-starters')
    rows=[]
    for i in range(27):
        r=dict(id=f'local_{i}',label=f'My sound {i}',category='custom',seconds=2.)
        rows.append(r);(deck.CLIPS/(r['id']+'.wav')).write_bytes(sample)
    retired=[]
    for ident in sorted(deck.LEGACY_STARTER_IDS):
        r=dict(id=ident,label='Old starter',category='cartoon',seconds=2.)
        retired.append(r);(deck.CLIPS/(ident+'.wav')).write_bytes(sample)
    assert len(retired)==26
    deck.save_catalog(rows+retired)
    prior=deck.CATALOG.read_bytes()
    levels=deck.ROOT/'levels.json';levels.write_text('{"mic_gain":1.73,"pad_gain":0.08,"master":0.95}')
    deck.migrate_keybinds(rows)
    assert deck.load_catalog()==rows and (deck.ROOT/'catalog.before-starter-retirement.json').read_bytes()==prior
    assert all(r['keybind']==deck.KEYS[i].upper() for i,r in enumerate(rows))
    assert len(list(deck.CLIPS.glob('*.wav')))==53
    assert deck.load_catalog()==rows
    # Stereo opposite-phase regression: old mono average yielded only coherent initial click.
    stereo=np.stack([x,-x],axis=1);stereo[:120,:]=.35
    path=deck.ROOT/'synthetic-stereo.wav';path.write_bytes(wav_bytes(stereo,2))
    mixed=deck.load_clip(path);assert deck.audio_stats(mixed[120:])[1]>.05
    imported=deck.import_clip(path,0,2);y=deck.load_clip(deck.CLIPS/(imported['id']+'.wav'))
    assert len(y)==n and deck.audio_stats(y[120:])[1]>.05
    quiet=deck.ROOT/'quiet.wav';quiet.write_bytes(wav_bytes(x*.02))
    q=deck.import_clip(quiet,0,2);q_audio=deck.load_clip(deck.CLIPS/(q['id']+'.wav'))
    assert deck.audio_stats(q_audio)[1]>deck.audio_stats(deck.load_clip(quiet))[1]*5
    silent=deck.ROOT/'silent.wav';silent.write_bytes(wav_bytes(np.zeros(n,np.float32)))
    try:deck.import_clip(silent,0,2);raise AssertionError('Accepted silent import')
    except ValueError:pass
    # Frame-preserving output and monitor. No actual stream is opened.
    m=deck.Mixer();m.live=True;m.monitor=object();m.play('test',x)
    out=[];mon=[]
    for _ in range(100):
        a=np.zeros((960,2),np.float32);m.transmit(a,960,None,None);out.append(a[:,0].copy())
        for _ in range(2):
            bfr=np.zeros((480,2),np.float32);m.monitor_transmit(bfr,480,None,None);mon.append(bfr[:,0].copy())
    expected=x*m.pad_gain*m.master
    assert np.allclose(np.concatenate(out),expected)
    assert np.allclose(np.concatenate(mon),expected) and m.monitorq.short==0
    assert m.pad_frames==n and m.last_pad_peak>0 and m.last_monitor_peak>0
    # The extended PADS range is a real 2x gain below limiter, both buses.
    m.stop();m.live=True;m.monitor=object();m.pad_gain=2.;m.master=.9
    signal=np.full(deck.BLOCK*2,.07,np.float32);m.play('2x',signal)
    a=np.zeros((deck.BLOCK,2),np.float32);bfr=np.zeros_like(a)
    m.transmit(a,deck.BLOCK,None,None);m.monitor_transmit(bfr,deck.BLOCK,None,None)
    assert np.allclose(a[:,0],.07*2*.9) and np.allclose(bfr[:,0],.07*2*.9)
    m.play('limit',np.full(deck.BLOCK,.95,np.float32))
    m.transmit(a,deck.BLOCK,None,None);m.monitor_transmit(bfr,deck.BLOCK,None,None)
    assert np.max(np.abs(a))<=.82 and np.max(np.abs(bfr))<=.82
    m.stop();m.live=True
    # Arbitrary frame sizes across both buses.
    fifo=deck.SampleFIFO();fifo.feed(np.arange(960,dtype=np.float32));fifo.feed(np.arange(960,1920,dtype=np.float32))
    a,n1=fifo.read(300);b,n2=fifo.read(1620)
    assert n1==300 and n2==1620 and np.array_equal(np.r_[a,b],np.arange(1920))
    voice=np.sin(np.arange(deck.BLOCK)*2*np.pi*220/deck.RATE).astype(np.float32)*.1
    for effect in deck.EFFECTS:
        m.effect=effect
        for _ in range(15):
            m.micq.put_nowait(voice);a=m.render(deck.BLOCK)
            assert np.isfinite(a).all() and np.max(np.abs(a))<=.82
    # Requested profiles are distinct, finite and safe; obsolete options absent.
    assert deck.EFFECTS==('Clean','Masked Hero','Demon','High Pitch','Deep Voice','Podium','UWU','E-girl','Goth Mommy Milkers')
    n=np.arange(deck.BLOCK)
    rich=(.40*np.sin(n*2*np.pi*180/deck.RATE)+.18*np.sin(n*2*np.pi*2400/deck.RATE)).astype(np.float32)
    outputs=[]
    for name in ('UWU','E-girl','Goth Mommy Milkers'):
        m.set_effect(name)
        for _ in range(24):o=m.fx(rich)
        assert np.isfinite(o).all() and np.max(np.abs(o))<=.82
        outputs.append(o.copy())
    assert all(not np.allclose(outputs[i],outputs[j]) for i in range(3) for j in range(i))
    m.set_effect('Radio');assert m.effect=='Clean'
    m.stop()
    p=deck.CLIPS/'local_0.wav';r=deck.import_clip(p,0,.1);assert r['seconds']==.1
    try:deck.import_clip(p,0,181);raise AssertionError('Accepted >180 seconds')
    except ValueError:pass
    root=tk.Tk();root.withdraw();b=deck.Board(root);root.update();assert len(b.padwidgets)==27
    assert tuple(b.effectbox.cget('values'))==deck.EFFECTS and int(b.effectbox.cget('width'))>=19
    assert b.outs and abs(b.mix.mic_gain-1.73)<.0001 and abs(b.mix.pad_gain-.08)<.0001
    slip=b.rows[deck.KEYS.index('t')];slip['label']='Slip SFX';pink=b.rows[0];pink['label']='Girl Diarrhea Explosive'
    b.draw();b.route='preview'
    assert deck.pad_color(slip)=='#ffdf66' and deck.pad_color(pink)=='#ff69c6'
    b.key(SimpleNamespace(widget=root,keysym='t'));old=b.padwidgets[slip['id']][2];assert old[0] and old[1]
    b.mix.render(deck.BLOCK);b.paint_states();assert b.mix.active_id==slip['id']
    b.key(SimpleNamespace(widget=root,keysym='t'));new=b.padwidgets[slip['id']][2];assert new[1]!=old[1]
    b.mix.render(deck.BLOCK);b.paint_states();b.hit(pink)
    assert b.padwidgets[pink['id']][2][0] and not b.padwidgets[slip['id']][2][0]
    b.mix.render(deck.BLOCK);b.paint_states()
    while b.mix.active_id:b.mix.render(deck.BLOCK)
    b.paint_states();assert not any(v[2][0] for v in b.padwidgets.values())
    # Existing shortcuts are stable by id; assignments allow letters/numbers/F keys/modifiers.
    b.assign_keybind(slip,'ctrl+shift+F6')
    assert slip['keybind']=='Ctrl+Shift+F6'
    try:b.assign_keybind(pink,'Ctrl+Shift+F6');raise AssertionError('Duplicate keybind accepted')
    except ValueError:pass
    assert pink['keybind']=='1'
    old_pending=b.pending_pad
    entry=deck.ttk.Entry(root)
    assert b.key(SimpleNamespace(widget=entry,keysym='F6',keycode=117,state=5)) is None
    assert b.pending_pad==old_pending
    b.key(SimpleNamespace(widget=root,keysym='F6',keycode=117,state=5));assert b.pending_pad==slip['id']
    b.mix.render(deck.BLOCK);assert b.mix.active_id==slip['id']
    modal=tk.Toplevel(root);modal.grab_set()
    assert b.key(SimpleNamespace(widget=root,keysym='Escape',state=0)) is None and b.mix.active_id==slip['id']
    modal.grab_release();modal.destroy()
    b.key(SimpleNamespace(widget=root,keysym='Escape',state=0));b.mix.render(deck.BLOCK);assert b.mix.active_id is None
    assert deck.event_keybind(SimpleNamespace(keysym='exclam',keycode=49,state=1))=='Shift+1'
    assert deck.event_keybind(SimpleNamespace(keysym='a',keycode=65,state=0x20000))=='Alt+A'
    try:deck.normalize_keybind('Escape');raise AssertionError('Esc assigned')
    except ValueError:pass
    b.assign_keybind(slip,None);assert slip['keybind'] is None
    b.assign_keybind(pink,'F12');pink['label']='Renamed custom';b.rows.reverse();deck.save_catalog(b.rows)
    restored=deck.load_catalog()
    assert next(r for r in restored if r['id']==pink['id'])['keybind']=='F12'
    assert next(r for r in restored if r['id']==slip['id'])['keybind'] is None
    assert len({r['keybind'] for r in restored if r['keybind']})==sum(r['keybind'] is not None for r in restored)
    b.diagnostics();assert any(isinstance(w,tk.Toplevel) for w in root.winfo_children())
    # UI lock is off each launch; mocked global registration prevents duplicate focused dispatch.
    assert not b.pad_lock.active and b.lock_keys=={}
    fake=FakeAPI();b.pad_lock=hotkeys.GlobalHotkeys(lambda:fake)
    b.assign_keybind(slip,'Ctrl+Shift+F6')
    with patch.object(deck.messagebox,'askyesno',return_value=True):b.toggle_pad_lock()
    assert b.pad_lock.active and b.lock_keys['Ctrl+Shift+F6']==slip['id']
    assert 'PAD LOCK ON' in b.lockbtn.cget('text')
    b.pending_pad=None
    assert b.key(SimpleNamespace(widget=root,keysym='F6',keycode=117,state=5))=='break'
    assert b.pending_pad is None
    reg=next(i for i,(mods,vk) in fake.registered.items() if vk==117 and mods==(hotkeys.MOD_NOREPEAT|6))
    fake.msgs.put(reg);time.sleep(.04);b.poll_pad_lock();assert b.pending_pad==slip['id']
    fake.msgs.put(hotkeys.EMERGENCY_ID);b.pad_lock.thread.join(1);b.poll_pad_lock()
    assert not b.lock_keys and not fake.registered and 'OFF' in b.lockbtn.cget('text')
    fake=FakeAPI();b.pad_lock=hotkeys.GlobalHotkeys(lambda:fake)
    with patch.object(deck.messagebox,'askyesno',return_value=True):b.toggle_pad_lock()
    b.unlock_for_edit();assert not b.lock_keys and not fake.registered

    b.close()
    assert json.loads(levels.read_text())==dict(mic_gain=1.73,pad_gain=.08,master=.95)
    # Verify the actual Scale control and persistence at maximum 200%.
    point('gain-settings');deck.save_catalog([])
    (deck.ROOT/'levels.json').write_text('{"mic_gain":1.25,"pad_gain":2.0,"master":0.95}')
    root=tk.Tk();root.withdraw();b=deck.Board(root);root.update()
    def all_scales(w):
        for child in w.winfo_children():
            if isinstance(child,tk.Scale):yield child
            yield from all_scales(child)
    scales=list(all_scales(root));pad=next(t for t in scales if float(t.cget('to'))==200.)
    assert pad.get()==200 and b.mix.pad_gain==2.
    b.close();assert json.loads((deck.ROOT/'levels.json').read_text())['pad_gain']==2.
    point('older-empty');deck.save_catalog([]);assert deck.load_catalog()==[] and not list(deck.CLIPS.iterdir())
    point('orphan');(deck.CLIPS/'custom.wav').write_bytes(sample);assert deck.load_catalog()==[]
    # Official release format, digest required, only verified app file extracted.
    v='v1.0.11';name='Soundboard-Windows-x64-'+v+'.zip'
    asset_url='https://github.com/lyopz/Soundboard/releases/download/'+v+'/'+name
    release=dict(tag_name=v,html_url='https://github.com/lyopz/Soundboard/releases/tag/'+v,assets=[dict(name=name,size=123,browser_download_url=asset_url,digest='sha256:'+'a'*64)])
    info=updater.release_info(release);assert info['asset']['size']==123
    release['assets'][0]['digest']=None;assert updater.release_info(release)['asset'] is None
    release['assets'][0]['digest']='sha256:'+'a'*64;release['assets'][0]['browser_download_url']='https://evil.test/update.zip'
    assert updater.release_info(release)['asset'] is None
    assert not updater.safe_https('http://github.com/file') and not updater.safe_https('https://github.com.evil.test/file')
    archive=Path(temp)/'good.zip';exe=Path(temp)/'fake.exe'
    with zipfile.ZipFile(archive,'w') as z:z.writestr('Soundboard.exe',b'MZexample');z.writestr('Setup.exe',b'MZnever run')
    assert updater.extract_app(archive,exe)==hashlib.sha256(b'MZexample').hexdigest()
    assert exe.read_bytes()==b'MZexample'
    with zipfile.ZipFile(archive,'w') as z:z.writestr('Soundboard.exe',b'MZexample');z.writestr('../evil',b'bad')
    try:updater.extract_app(archive,exe);raise AssertionError('Accepted unsafe archive')
    except ValueError:pass
    # Mock the updater's process boundaries: verified bytes replace only target;
    # a failed startup restores the old executable, with personal files untouched.
    local=Path(temp)/'fake-local';install=local/'Programs'/'Soundboard';install.mkdir(parents=True)
    target=install/'Soundboard.exe';target.write_bytes(b'MZold')
    personal=local/'Soundboard';(personal/'updates').mkdir(parents=True)
    catalog=personal/'catalog.json';catalog.write_text('[]')
    def make_stage(name):
        stage=personal/'updates'/name;stage.mkdir()
        (stage/'Updater.exe').write_bytes(b'MZlocalhelper')
        new=b'MZnew';(stage/'Soundboard.new.exe').write_bytes(new)
        (stage/'update.json').write_text(json.dumps(dict(target=str(target),pid=99999,version='v1.0.11',exe_sha256=hashlib.sha256(new).hexdigest())))
        return stage
    with patch.dict(os.environ,{'LOCALAPPDATA':str(local)}):
        stage=make_stage('stage-mock-fail')
        with patch.object(updater.sys,'executable',str(stage/'Updater.exe')),patch.object(updater,'wait_for_pid'),patch.object(updater.subprocess,'run',return_value=SimpleNamespace(returncode=1)),patch.object(updater.subprocess,'Popen') as launched:
            try:updater.apply_update(stage,personal);raise AssertionError('Failed self-test accepted')
            except RuntimeError:pass
            assert target.read_bytes()==b'MZold' and 'restored' in (stage/'result.txt').read_text() and launched.called
        stage=make_stage('stage-mock-success')
        def mock_selftest(*args,**kwargs):
            data=Path(kwargs['env']['SOUNDBOARD_DATA']);data.mkdir();(data/'catalog.json').write_text('[]')
            return SimpleNamespace(returncode=0)
        with patch.object(updater.sys,'executable',str(stage/'Updater.exe')),patch.object(updater,'wait_for_pid'),patch.object(updater.subprocess,'run',side_effect=mock_selftest),patch.object(updater.subprocess,'Popen') as launched:
            updater.apply_update(stage,personal)
            assert target.read_bytes()==b'MZnew' and (stage/'previous.exe').read_bytes()==b'MZold' and launched.called
        assert catalog.read_text()=='[]'
print('Passed: fresh zero; 26 generated retired/27 personal retained; catalog backup and files retained; stereo and quiet import; full variable-frame pad and monitor; true 200% gain and limiter, slider/persistence; nine FX with distinct UWU/E-girl/Goth profiles; pad hotkeys including custom combos, conflict, editor/modal exclusion, Esc, persistence; mocked RegisterHotKey fail-closed, partial conflict, no repeat, global dispatch, emergency unlock, edit unlock, no duplicate; diagnostic UI; release digest/URL/archive validation and mocked atomic apply/rollback; no real audio or update execution.')
