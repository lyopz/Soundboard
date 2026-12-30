"""Nested performance-grid tests using only original synthetic nonmusical sample pulses."""
import os,tempfile,wave,json,copy
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import numpy as np
with tempfile.TemporaryDirectory() as temp:
    os.environ['SOUNDBOARD_DATA']=temp
    import deck,beat_engine as be,performance_engine as pe,performance_lab as pl,tkinter as tk
    beat=be.BeatLibrary(deck.ROOT);perf=pe.PerformanceLibrary(beat)
    assert not beat.list_samples() and not list(perf.bounces.iterdir()) and perf.load_draft() is None
    # Synthetic single nonmusical noise bursts with a little high-frequency material.
    rng=np.random.default_rng(17);n=4800
    pulse=(rng.normal(0,.08,n)*np.exp(-np.arange(n)/600)).astype(np.float32)
    path=Path(temp)/'own-sample.wav';pe.write_wav(path,pulse)
    row=beat.add_sample(path,0,.1,deck.import_clip)
    row2=beat.add_sample(path,0,.1,deck.import_clip)
    source_path=beat.samples/(row['id']+'.wav');original=source_path.read_bytes()
    own=deck.load_clip(source_path)
    slot=perf.sample_slot(row)
    assert len(pe.process_sample(own,dict(pitch=12)))==round(len(own)/2)
    assert len(pe.process_sample(own,dict(pitch=-12)))==round(len(own)*2)
    shortened=pe.process_sample(own,dict(decay=35));assert len(shortened)==round(len(own)*.35) and shortened[-1]==0
    high=np.sin(2*np.pi*12000*np.arange(n)/be.RATE).astype(np.float32)*.1
    filtered=pe.process_sample(high,dict(lowpass=700))
    assert np.sqrt(np.mean(filtered**2))<np.sqrt(np.mean(high**2))*.1
    assert source_path.read_bytes()==original
    project=perf.new_nested(slot);assert project['tracks'][0]['steps'][0]
    second=beat.new_track(row2['id']);second['steps'][4]=True;project['tracks'].append(second)
    project['bpm']=137;project['master']=.45
    sealed=perf.seal(slot,project,deck.load_clip);old=sealed['bounce_id'];old_path=perf.source_path(sealed)
    assert old_path.is_file() and len(deck.load_clip(old_path))==round(16*be.RATE*60/(137*4))
    slots=perf.empty_slots();slots[2]=sealed;slots[2]['knobs']=dict(gain=1.3,pitch=-3,lowpass=4500,decay=70)
    perf.save_board('Original grid',slots,.72)
    reopened=perf.new_nested(sealed);assert reopened==project
    reopened['tracks'][1]['steps'][8]=True
    changed=perf.seal(sealed,reopened,deck.load_clip)
    assert changed['bounce_id']!=old and old_path.is_file() and source_path.read_bytes()==original
    slots[2]=changed;perf.save_board('Changed grid',slots,.62);perf.save_draft(slots,.62,'Changed grid')
    original_grid=perf.load_board('Original grid')
    assert original_grid['slots'][2]['bounce_id']==old and original_grid['slots'][2]['knobs']['pitch']==-3
    assert perf.load_board('Changed grid')['slots'][2]['project']['tracks'][1]['steps'][8]
    assert perf.load_draft()['active_board']=='Changed grid'
    # Explicit kit creation only; repeat is idempotent and no normal pad gets a sound.
    before=len(beat.list_samples());kit=perf.load_original_kit()
    assert len(kit)==8 and len(beat.list_samples())==before+8
    assert [k['id'] for k in perf.load_original_kit()]==[k['id'] for k in kit]
    for r in kit:
        y=deck.load_clip(beat.samples/(r['id']+'.wav'))
        assert len(y)>100 and len(y)<be.RATE and np.isfinite(y).all() and .25<float(np.max(np.abs(y)))<.42
    assert not list(deck.CLIPS.iterdir())
    # Performance voices and sequencer share the existing local/cable bus once.
    mix=deck.Mixer();mix.live=True;mix.monitor=object();mix.master=.95
    y=np.full(960*6,.04,np.float32)
    mix.beat.set_performance_master(.8);mix.beat.performance_play(3,y,1.25)
    a=np.zeros((960,2),np.float32);b=np.zeros_like(a)
    mix.transmit(a,960,None,None);mix.monitor_transmit(b,960,None,None)
    expected=.04*1.25*.8*.95
    assert np.all(a==0) and np.allclose(b[:,0],expected)
    mix.beat.set_send(True);mix.transmit(a,960,None,None);mix.monitor_transmit(b,960,None,None)
    assert np.allclose(a[:,0],expected) and np.allclose(b[:,0],expected)
    mix.beat.configure(120,.5,[('sequence',y,[True]+[False]*15,.5)]);mix.beat.play()
    mix.transmit(a,960,None,None);mix.monitor_transmit(b,960,None,None)
    assert np.allclose(a[:,0],expected+.04*.5*.5*.95) and np.allclose(a,b)
    frame=mix.beat.frame;mix.beat.performance_play(3,y,.5)
    mix.transmit(a,960,None,None);assert mix.beat.frame==frame+960
    for i in range(25):mix.beat.performance_play(i,y,.1)
    mix.render(1);assert len(mix.beat.performance_voices)<=16
    mix.beat.stop_performance();mix.render(960);assert not mix.beat.performance_voices and mix.beat.active
    mix.stop();assert not mix.beat.active and not mix.beat.send_to_cable and not mix.beat.performance_voices
    # Old standalone board and draft remain intact when editing nested projects.
    standalone=[beat.new_track(row['id'])];standalone[0]['steps'][1]=True
    beat.save_pattern('Old Standalone',122,.33,standalone);beat.save_draft(122,.33,standalone,'Old Standalone')
    prior=(beat.draft.read_bytes(),beat.pattern_path('Old Standalone').read_bytes())
    root=tk.Tk();root.withdraw();board=deck.Board(root);root.update();lab=board.lab
    assert len(lab.widgets)==64 and len(lab.editor.padwidgets)==128 and lab.active_board=='Changed grid'
    for width,height in [(550,250),(625,325),(940,530)]:
        lab.resize(SimpleNamespace(width=width,height=height));lab.draw();root.update_idletasks()
        rw,rh=lab.grid.winfo_reqwidth(),lab.grid.winfo_reqheight()
        assert rw<=width and rh<=height,(width,height,rw,rh,lab.size)
        print('Performance 64-pad matrix fit',width,height,'requested',rw,rh)
    lab.select(2);lab.open_editor(2);assert lab.context_slot==2 and lab.editor.tracks[1]['steps'][8]
    lab.editor.toggle_step(lab.editor.tracks[0],5);assert lab.slots[2]['dirty']
    prior_bounce=lab.slots[2]['bounce_id'];lab.seal()
    assert lab.slots[2]['bounce_id']!=prior_bounce and not lab.slots[2]['dirty']
    lab.back_grid();lab.knobs['pitch'].set_value(5,True);lab.knobs['lowpass'].set_value(1200,True)
    assert lab.slots[2]['knobs']['pitch']==5 and lab.slots[2]['knobs']['lowpass']==1200
    board.route='preview';lab.launch(2);board.mix.render(960);assert 2 in board.mix.beat.performance_active
    lab.open_standalone();assert lab.context_slot is None and lab.editor.active_board=='Old Standalone' and lab.editor.tracks==standalone
    assert beat.draft.read_bytes()==prior[0] and beat.pattern_path('Old Standalone').read_bytes()==prior[1]
    with patch.object(pl.simpledialog,'askstring',return_value='Saved nested grid'):
        lab.save_board()
    assert perf.load_board('Saved nested grid')['slots'][2]['knobs']['pitch']==5
    board.close()
    assert perf.load_draft()['active_board']=='Saved nested grid' and beat.draft.read_bytes()==prior[0]
    assert not list(deck.CLIPS.iterdir()) and json.loads(deck.CATALOG.read_text())==[]
    print('Passed: stable 64 squares, two-level project seal/reopen and old bounce preservation, 4 sampler dials, original kit optional/idempotent, mixed routing once and polyphony cap, outer named/draft and independent prior standalone, UI fit. No actual audio streams.')
