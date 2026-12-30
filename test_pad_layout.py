"""Offscreen matrix fit, stable bank order and Beat Lab retention; no audio streams."""
import os,tempfile,json,wave,math
from pathlib import Path
from types import SimpleNamespace
import numpy as np

with tempfile.TemporaryDirectory() as temp:
    os.environ['SOUNDBOARD_DATA']=temp
    import tkinter as tk,deck,beat_engine as be
    # Synthetic nonmusical WAV impulse, never output.
    x=np.zeros(4800,np.float32);x[:100]=np.linspace(.12,0,100)
    sample=deck.CLIPS/'local_0.wav'
    with wave.open(str(sample),'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(48000);w.writeframes((x*32767).astype('<i2').tobytes())
    data=sample.read_bytes()
    rows=[]
    for i in range(27):
        ident=f'local_{i}';(deck.CLIPS/(ident+'.wav')).write_bytes(data)
        rows.append(dict(id=ident,label=f'Personal clip number {i}',category='custom',seconds=.1))
    deck.migrate_keybinds(rows);deck.save_catalog(rows)
    levels=deck.ROOT/'levels.json';levels.write_text('{"mic_gain":1.73,"pad_gain":0.08,"master":0.95}')
    lib=be.BeatLibrary(deck.ROOT)
    source=Path(temp)/'sample.wav';source.write_bytes(data)
    r=lib.add_sample(source,0,.1,deck.import_clip);t=lib.new_track(r['id']);t['steps'][0]=True
    lib.save_pattern('Personal Board',132,.42,[t]);lib.save_draft(132,.42,[t],'Personal Board')
    before_catalog=deck.CATALOG.read_bytes();before_board=lib.pattern_path('Personal Board').read_bytes()
    root=tk.Tk();root.withdraw();b=deck.Board(root);root.update()
    assert len(b.padwidgets)==27 and list(b.padwidgets)==[r['id'] for r in rows]
    assert len(b.grid.winfo_children())==32 # blank hardware slots
    for width,height in [(742,185),(742,245),(1120,430),(1160,510)]:
        b.resize_pads(SimpleNamespace(width=width,height=height));b.draw();root.update_idletasks()
        rw,rh=b.grid.winfo_reqwidth(),b.grid.winfo_reqheight()
        assert rw<=width and rh<=height,(width,height,rw,rh,b.pad_size)
        assert len(b.padwidgets)==27 and list(b.padwidgets)==[r['id'] for r in rows]
        assert all(int(cv.cget('width'))==int(cv.cget('height')) for cv,_,_ in b.padwidgets.values())
        print('27-pad matrix fit',width,height,'requested',rw,rh,'square',next(iter(b.padwidgets.values()))[0].cget('width'))
    # Playing/retrigger keeps actual pad order and only active light.
    b.route='preview';b.key(SimpleNamespace(widget=root,keysym='t',state=0))
    target=rows[deck.KEYS.index('t')]['id']
    assert b.padwidgets[target][2][0] and sum(v[2][0] for v in b.padwidgets.values())==1
    b.mix.render(deck.BLOCK);b.paint_states()
    before=b.padwidgets[target][2]
    b.key(SimpleNamespace(widget=root,keysym='t',state=0))
    assert b.padwidgets[target][2][0] and b.padwidgets[target][2]!=before
    b.mix.render(deck.BLOCK)
    while b.mix.active_id:b.mix.render(deck.BLOCK)
    b.paint_states();assert not any(v[2][0] for v in b.padwidgets.values())
    # Extend library to 70. Banks contain 64 + 6, preserve order and global keys.
    for i in range(27,70):
        ident=f'local_{i}';(deck.CLIPS/(ident+'.wav')).write_bytes(data)
        b.rows.append(dict(id=ident,label=f'Personal clip {i}',category='custom',seconds=.1))
    deck.migrate_keybinds(b.rows);b.assign_keybind(b.rows[69],'F9')
    b.pad_available=(742,185);b.draw();root.update_idletasks()
    assert b.bank_count()==2 and len(b.padwidgets)==64 and list(b.padwidgets)==[r['id'] for r in b.rows[:64]]
    assert b.grid.winfo_reqheight()<=185 and b.grid.winfo_reqwidth()<=742
    assert b.prevbank.cget('state')=='disabled' and b.nextbank.cget('state')=='normal'
    # Offscreen assigned hotkey plays without auto-moving bank.
    b.key(SimpleNamespace(widget=root,keysym='F9',state=0))
    b.mix.render(deck.BLOCK);assert b.mix.active_id==b.rows[69]['id'] and b.pad_bank==0
    bank_width=next(iter(b.padwidgets.values()))[0].cget('width');b.change_bank(1);assert list(b.padwidgets)==[r['id'] for r in b.rows[64:]] and b.padwidgets[b.rows[69]['id']][2][0];assert next(iter(b.padwidgets.values()))[0].cget('width')==bank_width and len(b.grid.winfo_children())==64
    b.change_bank(-1);assert b.pad_bank==0 and len(b.padwidgets)==64
    # Beat tab remains independent; board is restored and tab switch keeps playing.
    assert b.lab.editor.active_board=='Personal Board' and b.lab.editor.bpm==132 and b.lab.editor.tracks==[t]
    b.tabs.select(b.beatpage);b.tab_changed();b.lab.editor.play();b.mix.render(deck.BLOCK)
    frame=b.mix.beat.frame;assert b.mix.beat.active
    b.tabs.select(b.padpage);b.tab_changed()
    assert b.mix.beat.active and b.mix.beat.frame==frame and b.route=='preview'
    b.close()
    saved=json.loads(deck.CATALOG.read_text())
    assert [r['id'] for r in saved]==[f'local_{i}' for i in range(70)]
    assert saved[69]['keybind']=='F9' and saved[14]['keybind']=='T'
    assert json.loads(levels.read_text())==dict(mic_gain=1.73,pad_gain=.08,master=.95)
    assert lib.pattern_path('Personal Board').read_bytes()==before_board
    print('Passed: Launchpad matrix no scroll, 27 pads fit at compact/full, fixed banks of 64, offscreen key works, active flash, stable order/keybinds/levels and untouched Beat board. No audio streams.')
