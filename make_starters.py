import numpy as np, wave, io, json, hashlib
from pathlib import Path
from shared import entry
ROOT=Path(__file__).parent
DIR=ROOT/'shared'
(DIR/'clips').mkdir(parents=True,exist_ok=True)
(DIR/'entries').mkdir(exist_ok=True)
rng=np.random.default_rng(2126)
rate=48000
names=[("Tiny squeak","cartoon",.30,900)]
for i,(label,category,sec,f) in enumerate(names):
    t=np.arange(round(sec*rate))/rate
    n=rng.standard_normal(len(t))
    smooth=np.convolve(n,np.ones(48)/48,mode='same')
    fade=np.minimum(1,t/.02)*np.minimum(1,(sec-t)/.04)
    if category=='toilet':
        phase=2*np.pi*(f*t+f*.13*np.sin(10*t))
        y=(np.tanh(2*np.sin(phase)+.9*np.sin(phase*2)+smooth*3)*(.45+.5*np.sin(2*np.pi*11*t)**2))*np.exp(-t*2)
        if i==9:y=np.pad(y,(0,0))+np.roll(y,int(.17*rate))*.29
    elif label in ('Pop','Bonk','Tiny impact','Dramatic thud'):
        y=(np.sin(2*np.pi*f*t)+.4*n)*np.exp(-t*15)
    elif label in ('Record scratch','Static burst','Awkward wind','Reverse whoosh','Water splash','Deep rumble'):
        env=(t/sec)**2 if label=='Reverse whoosh' else np.exp(-1.7*t)
        y=(smooth+.08*n)*env+np.sin(2*np.pi*f/3*t)*.07
    else:
        phase=2*np.pi*(f*t+(i%3-1)*f*.5*t*t)+2*np.sin(2*np.pi*(3+i%5)*t)
        y=(np.sin(phase)+.22*np.sin(phase*2)+.05*smooth)*np.exp(-t*2)
    y*=fade
    pcm=(y/max(abs(y))*.25*32767).astype('<i2')
    b=io.BytesIO()
    with wave.open(b,'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(rate);w.writeframes(pcm.tobytes())
    data=b.getvalue();e=entry(data,label,category);h=e['sha256']
    (DIR/'clips'/f'{h}.wav').write_bytes(data)
    (DIR/'entries'/f'{h}.json').write_text(json.dumps(e,indent=2),encoding='utf8')
print('Generated',len(names),'original non-musical effects')
