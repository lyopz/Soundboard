"""Beat Lab regression tests; no live audio, microphone or global hotkeys."""
import os,tempfile,io,wave,json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
with tempfile.TemporaryDirectory() as temp:
    os.environ['SOUNDBOARD_DATA']=temp
    import deck,beat_engine as be, tkinter as tk, beat_lab
    # Nonmusical impulse tests: exact rounded sixteenth-note event clock at non-integer BPM.
    engine=be.BeatEngine();bpm=127;interval=be.RATE*60/(bpm*4)
    pulse=np.array([.20,0,0,0],np.float32)
    engine.configure(bpm,1.,[('clock',pulse,[True]*16,1.)]);engine.play()
    rendered=[];remaining=round(interval*64);sizes=(777,960,513,1024)
    while remaining:
        n=min(remaining,sizes[len(rendered)%4]);rendered.append(engine.render(n));remaining-=n
    arr=np.concatenate(rendered);hits=np.flatnonzero(arr>.1)
    assert np.array_equal(hits,np.array([round(i*interval) for i in range(64)]))
    assert engine.frame==round(interval*64)
    engine.stop();assert np.all(engine.render(960)==0) and not engine.active
    engine.audition('clock');assert engine.render(32)[0]==np.float32(.20) and not engine.active
    # Cable and local monitor use the same once-rendered beat. Preview never reaches cable.
    mix=deck.Mixer();mix.live=True;mix.monitor=object();mix.master=.95
    sound=np.full(960*3,.04,np.float32)
    mix.beat.configure(120,.5,[('sample',sound,[True]+[False]*15,.5)])
    mix.beat.play()
    a=np.zeros((960,2),np.float32);b=np.zeros_like(a)
    mix.transmit(a,960,None,None);mix.monitor_transmit(b,960,None,None)
    expected=.04*.5*.5*.95
    assert np.all(a==0) and np.allclose(b[:,0],expected)
    start=mix.beat.frame
    mix.beat.set_send(True);mix.transmit(a,960,None,None);mix.monitor_transmit(b,960,None,None)
    assert mix.beat.frame==start+960 and np.allclose(a[:,0],expected) and np.allclose(b[:,0],expected)
    # Voice and pad mix once; monitor contains beat + pad, never mic.
    mix.micq.put_nowait(np.full(960,.02,np.float32));mix.play('pad',np.full(960,.03,np.float32))
    mix.transmit(a,960,None,None);mix.monitor_transmit(b,960,None,None)
    assert np.allclose(a[:,0],(.02*mix.mic_gain+.03*mix.pad_gain+.04*.5*.5)*mix.master)
    assert np.allclose(b[:,0],(.03*mix.pad_gain+.04*.5*.5)*mix.master)
    mix.stop();assert not mix.beat.active and not mix.beat.send_to_cable
    # Local preview route (no live mic) outputs beat to selected local stream.
    mix.beat.configure(120,.5,[('sample',sound,[True]+[False]*15,.5)])
    mix.beat.play();mix.transmit(a,960,None,None)
    assert np.allclose(a[:,0],expected)
    mix.stop()
    # Local sample library + named boards + draft: keep pad library empty.
    source=Path(temp)/'user-pulse.wav'
    wave_data=np.zeros(be.RATE//5,np.float32);wave_data[:500]=np.linspace(.25,0,500)
    with wave.open(str(source),'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(be.RATE);w.writeframes((wave_data*32767).astype('<i2').tobytes())
    lib=be.BeatLibrary(deck.ROOT);assert lib.list_samples()==[] and lib.list_patterns()==[]
    sample=lib.add_sample(source,0,.2,deck.import_clip)
    assert (lib.samples/(sample['id']+'.wav')).exists() and not list(deck.CLIPS.iterdir())
    tracks=[lib.new_track(sample['id'])]
    tracks[0]['steps'][0]=True;tracks[0]['steps'][7]=True;tracks[0]['gain']=.82
    lib.rename_sample(sample['id'],'Test percussion')
    lib.save_pattern('Board One',137,.44,tracks)
    lib.save_pattern('Board Two',96,.30,tracks)
    lib.save_draft(137,.44,tracks,'Board One')
    data,name=lib.load_draft();assert name=='Board One' and data['tracks']==tracks
    assert lib.load_pattern('Board One')['bpm']==137 and lib.load_pattern('Board Two')['bpm']==96
    try:lib.save_pattern('../escape',120,.5,tracks);raise AssertionError('Unsafe board name accepted')
    except ValueError:pass
    # Offscreen actual Tk construction. Check two tabs and full matrix at both sizes.
    root=tk.Tk();root.withdraw();board=deck.Board(root);root.update()
    lab=board.lab.editor;assert len(board.tabs.tabs())==2 and not board.rows
    assert len(lab.padwidgets)==128 and lab.active_board=='Board One' and lab.tracks==tracks
    assert not lab.engine.active and not lab.engine.send_to_cable
    for width,height in [(742,250),(742,330),(1150,530)]:
        lab.resize(SimpleNamespace(width=width,height=height));lab.draw();root.update_idletasks()
        rw,rh=lab.matrix.winfo_reqwidth(),lab.matrix.winfo_reqheight()
        assert rw<=width and rh<=height,(width,height,rw,rh,lab.size)
        assert len(lab.padwidgets)==128
        print('Matrix fit',width,height,'requested',rw,rh,'pad',lab.size)
    board.route='preview' # no actual audio stream
    board.tabs.select(board.beatpage);board.tab_changed()
    lab.play();board.mix.render(960);assert lab.engine.active
    frame=lab.engine.frame
    board.tabs.select(board.padpage);board.tab_changed()
    assert lab.engine.active and lab.engine.frame==frame and board.route=='preview'
    board.mix.render(960);assert lab.engine.frame==frame+960
    lab.toggle_step(lab.tracks[0],3);lab.flush_draft()
    assert lib.load_draft()[0]['tracks'][0]['steps'][3] is True
    assert not lib.load_pattern('Board One')['tracks'][0]['steps'][3]
    with patch.object(beat_lab.simpledialog,'askstring',return_value='Board Three'):
        lab.save_board()
    assert lib.load_pattern('Board Three')['tracks'][0]['steps'][3] is True
    lab.boardvar.set('Board Two')
    with patch.object(beat_lab.messagebox,'askyesno',return_value=True):lab.load_board()
    board.mix.render(960);assert not lab.engine.active and lab.bpm==96
    board.close()
    assert lib.load_draft()[1]=='Board Two'
    assert not list(deck.CLIPS.iterdir()) and json.loads(deck.CATALOG.read_text())==[]
    print('Passed: 16-step exact fractional-BPM timing, variable frames, manual audition, local/cable isolation with voice+pad mix once, stop/reset, sample library, distinct named boards/draft, 8x16 no-scroll layout and tab state. No audio streams opened.')
