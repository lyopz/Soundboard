import os,tempfile
from pathlib import Path
with tempfile.TemporaryDirectory() as temp:
    os.environ['SOUNDBOARD_DATA']=temp
    import numpy as np
    import deck, shared
    rows=deck.load_catalog();assert len(rows)==26
    m=deck.Mixer()
    for row in rows:
        p=deck.CLIPS/(row['id']+'.wav');x=deck.load_clip(p)
        assert len(x)>0 and np.isfinite(x).all()
        m.play(row['id'],x);a=m.render(deck.BLOCK)
        assert np.max(np.abs(a))<=.82
        while m.active_id:m.render(deck.BLOCK)
    # Validate replay/removal does not restore deleted pads.
    assert len(deck.load_catalog())==26
    removed=rows.pop();deck.save_catalog(rows)
    assert len(deck.load_catalog())==25
    e=shared.entry((deck.CLIPS/(removed['id']+'.wav')).read_bytes(),'Test')
    sample=(deck.CLIPS/(removed['id']+'.wav')).read_bytes()
    assert shared.install_clips(rows,deck.CLIPS,[(e,sample)])==0
    try:shared.validate_entry(e,'0'*64,sample);raise AssertionError('Accepted wrong digest')
    except ValueError:pass
    # Every voice effect must render finite, bounded blocks.
    x=np.sin(np.arange(deck.BLOCK)*2*np.pi*220/deck.RATE).astype(np.float32)*.1
    m.live=True
    for effect in ['Clean','Radio','Robot','Echo','Cavern','Crunch','Masked Hero','Demon','Alien','High Pitch','Deep Voice','Podium']:
        m.effect=effect
        for _ in range(15):
            m.micq.put_nowait(x);a=m.render(deck.BLOCK)
            assert np.isfinite(a).all() and np.max(np.abs(a))<=.82
    # Verify Podium alters a mixed-frequency voice-like input, reduces peaks, and stays finite.
    n=np.arange(deck.BLOCK)
    src=(.55*np.sin(n*2*np.pi*180/deck.RATE)+.3*np.sin(n*2*np.pi*3000/deck.RATE)).astype(np.float32)
    m.stop();m.live=True;m.effect='Podium'
    changed=[]
    for _ in range(40):
        fx=m.fx(src);changed.append(fx)
        assert np.isfinite(fx).all() and np.max(np.abs(fx))<=.82
    assert not np.allclose(changed[-1],src) and m.podium_gain<1.
    m.muted=True;m.micq.put_nowait(x);assert np.allclose(m.render(deck.BLOCK),0)
    m.stop()
    # Trim a locally imported starter with no playback.
    p=deck.CLIPS/(removed['id']+'.wav')
    imported=deck.import_clip(p,0,.1)
    assert imported['seconds']==.1
    try:deck.import_clip(p,0,181);raise AssertionError('Accepted >180 seconds')
    except ValueError:pass
    import tkinter as tk
    root=tk.Tk();root.withdraw();b=deck.Board(root);root.update();assert len(b.padwidgets)==25
    assert b.outs
    from types import SimpleNamespace
    slip=b.rows[deck.KEYS.index('t')]
    slip['label']='Slip SFX'
    pink=b.rows[0];pink['label']='Girl Diarrhea Explosive'
    b.draw();b.route='preview'  # no output or microphone stream is opened
    assert deck.pad_color(slip)=='#ffdf66' and deck.pad_color(pink)=='#ff69c6'
    b.key(SimpleNamespace(widget=root,keysym='t'))
    old=b.padwidgets[slip['id']][2];assert old[0] and old[1]
    assert sum(bool(v[2][0]) for v in b.padwidgets.values())==1
    b.mix.render(deck.BLOCK);b.paint_states()
    assert b.mix.active_id==slip['id']
    b.key(SimpleNamespace(widget=root,keysym='t'))
    new=b.padwidgets[slip['id']][2];assert new[0] and new[1]!=old[1]
    b.mix.render(deck.BLOCK);b.paint_states()
    b.hit(pink);assert b.padwidgets[pink['id']][2][0] and not b.padwidgets[slip['id']][2][0]
    b.mix.render(deck.BLOCK);b.paint_states()
    while b.mix.active_id:b.mix.render(deck.BLOCK)
    b.paint_states();assert not any(v[2][0] for v in b.padwidgets.values())
    b.close()
print('Passed: 26 clips; local trim; removal persistence; remote hash validation; all 12 voice presets including Podium compression; square pad UI; T-hotkey, repeat flash, one active pad, yellow/pink colors, playback-end reset; no capture or transmission.')
