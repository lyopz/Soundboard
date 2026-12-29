from PIL import Image, ImageDraw, ImageFilter
from pathlib import Path
p=Path('assets');p.mkdir(exist_ok=True)
S=512
base=Image.new('RGBA',(S,S),(0,0,0,0))
shadow=Image.new('RGBA',(S,S),(0,0,0,0))
d=ImageDraw.Draw(shadow)
d.rounded_rectangle((29,34,483,491),radius=99,fill=(0,0,0,235))
base.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(10)))
d=ImageDraw.Draw(base)
d.rounded_rectangle((24,20,488,478),radius=94,fill='#11101b',outline='#4a4a61',width=4)
d.rounded_rectangle((39,35,473,463),radius=80,fill='#090913',outline='#232438',width=3)
# Chassis rail, transport indicator and brushed metal top cap
d.rounded_rectangle((65,64,448,144),radius=30,fill='#181a2b',outline='#343949',width=3)
d.rounded_rectangle((84,86,255,123),radius=12,fill='#090b17',outline='#2b3c50',width=3)
for i in range(10):
    height=[8,16,24,16,30,19,26,14,23,9][i]
    x=97+i*15
    d.rounded_rectangle((x,104-height/2,x+9,104+height/2),radius=3,fill='#36edca' if i<7 else '#f7eb81')
for x,c in [(322,'#292c3b'),(401,'#292c3b')]:
    d.ellipse((x-26,78,x+26,130),fill='#090a13',outline='#cbcade',width=3)
    d.arc((x-20,84,x+20,124),-170,55,fill='#626078',width=3)
    d.line((x,104,x+11,87),fill='#d9cffe',width=5)
# Physical 4x3 pad matrix with lit keys.
colors={(0,0):('#33ebcf','#09544d'),(1,2):('#ffe16a','#665218'),(2,1):('#fa67c5','#642145'),(3,0):('#9c79fa','#39296e')}
for row in range(3):
    for col in range(4):
        x=69+col*95;y=163+row*91
        d.rounded_rectangle((x-3,y-3,x+88,y+85),radius=14,fill='#03040a',outline='#303344',width=2)
        border,body=colors.get((col,row),('#414257','#232435'))
        d.rounded_rectangle((x,y,x+85,y+79),radius=12,fill=body,outline=border,width=4)
        d.rounded_rectangle((x+8,y+8,x+77,y+19),radius=5,fill=border)
        d.line((x+11,y+68,x+73,y+68),fill='#080914',width=3)
# Small footer transport chrome
d.rounded_rectangle((184,442,328,449),radius=4,fill='#615c79')
base.save(p/'soundboard-icon.png')
base.save(p/'soundboard.ico',sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
print('Created app icon at assets/soundboard.ico')
