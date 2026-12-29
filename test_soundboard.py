import os,tempfile,json
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
with tempfile.TemporaryDirectory() as temp:
    os.environ['SOUNDBOARD_DATA']=temp
    import numpy as np
    import deck,shared,tkinter as tk
    # Clean install creates exactly one starter.
    rows=deck.load_catalog();assert len(rows)==1
    starter=rows[0];assert starter['label']=='Tiny squeak'
    starter_path=deck.CLIPS/(starter['id']+'.wav');sample=starter_path.read_bytes()
    assert len(list(deck.CLIPS.glob('*.wav')))==1
    e=shared.entry(sample,'Test')
    try:shared.validate_entry(e,'0'*64,sample);raise AssertionError('Accepted wrong digest')
    except ValueError:pass
    # Removal is permanent, including after a version check and relaunch.
    deck.save_catalog([])
    before=deck.CATALOG.read_bytes()
    assert deck.load_catalog()==[] and starter_path.read_bytes()==sample
    root=tk.Tk();root.withdraw();b=deck.Board(root);root.update();assert len(b.padwidgets)==0
    with patch.object(deck.messagebox,'showinfo'),patch.object(deck.messagebox,'askyesno',return_value=False):
        b.finish_update(None,None)
        b.finish_update(('v1.0.5','https://github.com/lyopz/Soundboard/releases/tag/v1.0.5'),None)
    assert deck.CATALOG.read_bytes()==before and starter_path.read_bytes()==sample
    b.close();assert deck.load_catalog()==[]
    # Model an older 27-pad install (including its custom labels/settings and a tombstone).
    def point(name):
        deck.ROOT=Path(temp)/name;deck.ROOT.mkdir()
        deck.CLIPS=deck.ROOT/'clips';deck.CLIPS.mkdir()
        deck.CATALOG=deck.ROOT/'catalog.json'
    point('older-27')
    rows=[]
    for i in range(27):
        r=dict(id=f'old_{i}',label=f'My sound {i}',category='custom',seconds=starter['seconds'])
        rows.append(r);(deck.CLIPS/(r['id']+'.wav')).write_bytes(sample)
    tombstone=deck.CLIPS/(starter['id']+'.wav');tombstone.write_bytes(sample)
    deck.save_catalog(rows)
    levels=deck.ROOT/'levels.json';levels.write_text('{"mic_gain":1.73,"pad_gain":0.08,"master":0.95}')
    prior_catalog=deck.CATALOG.read_bytes();prior_levels=levels.read_bytes()
    assert deck.load_catalog()==rows and deck.CATALOG.read_bytes()==prior_catalog and levels.read_bytes()==prior_levels
    assert len(list(deck.CLIPS.glob('*.wav')))==28 and tombstone.read_bytes()==sample
    # Mixer and UI regressions using migrated personal pads.
    m=deck.Mixer()
    for row in rows:
        p=deck.CLIPS/(row['id']+'.wav');x=deck.load_clip(p)
        assert len(x)>0 and np.isfinite(x).all()
        m.play(row['id'],x);a=m.render(deck.BLOCK)
        assert np.max(np.abs(a))<=.82
        while m.active_id:m.render(deck.BLOCK)
    x=np.sin(np.arange(deck.BLOCK)*2*np.pi*220/deck.RATE).astype(np.float32)*.1
    m.live=True
    for effect in ['Clean','Radio','Robot','Echo','Cavern','Crunch','Masked Hero','Demon','Alien','High Pitch','Deep Voice','Podium']:
        m.effect=effect
        for _ in range(15):
            m.micq.put_nowait(x);a=m.render(deck.BLOCK)
            assert np.isfinite(a).all() and np.max(np.abs(a))<=.82
    n=np.arange(deck.BLOCK)
    src=(.55*np.sin(n*2*np.pi*180/deck.RATE)+.3*np.sin(n*2*np.pi*3000/deck.RATE)).astype(np.float32)
    m.stop();m.live=True;m.effect='Podium'
    for _ in range(40):
        fx=m.fx(src);assert np.isfinite(fx).all() and np.max(np.abs(fx))<=.82
    assert not np.allclose(fx,src) and m.podium_gain<1.
    m.muted=True;m.micq.put_nowait(x);assert np.allclose(m.render(deck.BLOCK),0)
    m.stop()
    p=deck.CLIPS/'old_0.wav'
    imported=deck.import_clip(p,0,.1);assert imported['seconds']==.1
    try:deck.import_clip(p,0,181);raise AssertionError('Accepted >180 seconds')
    except ValueError:pass
    root=tk.Tk();root.withdraw();b=deck.Board(root);root.update();assert len(b.padwidgets)==27
    assert b.outs and abs(b.mix.mic_gain-1.73)<.0001 and abs(b.mix.pad_gain-.08)<.0001
    slip=b.rows[deck.KEYS.index('t')];slip['label']='Slip SFX'
    pink=b.rows[0];pink['label']='Girl Diarrhea Explosive'
    b.draw();b.route='preview'  # no stream, only memory mix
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
    assert deck.CATALOG.read_bytes()==prior_catalog   # no synthetic test edits published to disk
    assert json.loads(levels.read_text())==json.loads(prior_levels)
    # An already-empty catalog and an old orphan file are never seeded.
    point('older-empty');deck.save_catalog([])
    assert deck.load_catalog()==[] and not list(deck.CLIPS.iterdir())
    point('older-orphan');(deck.CLIPS/'custom.wav').write_bytes(sample)
    assert deck.load_catalog()==[] and (deck.CLIPS/'custom.wav').read_bytes()==sample
    # URL release checks keep their verified boundary; no remote sound methods.
    with patch.object(shared,'download',return_value=json.dumps({'tag_name':'v1.0.5','html_url':'https://github.com/lyopz/Soundboard/releases/tag/v1.0.5'}).encode()):
        assert shared.check_release()==('v1.0.5','https://github.com/lyopz/Soundboard/releases/tag/v1.0.5')
    assert not hasattr(shared,'fetch_shared')
print('Passed: exactly one clean-install starter; permanent removal + relaunch/update; older 27 pads/settings/tombstone unchanged; empty/orphan libraries preserved; local trims, 12 voice effects, T-hotkey/active pad tests; no audio streams or remote sound import.')
