"""Typeset labeled VEM plates from lossless TIFF frame masters. No inference."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import cv2 as cv
import numpy as np
import pymupdf
import reportlab
from PIL import Image
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

import aerial_contours as ac

ROOT = ac.ROOT
REG = ROOT/'regional-landmarks'
DOC = ROOT/'doc/vem-letter'
FIG = DOC/'figures'
TIFF = DOC/'tiff'
CONTACT = DOC/'visual-atlas.pdf'
TIMES = (12, 36, 60, 84, 108)
NAVY = '#102e43'
TEAL = '#006964'
INK = '#18354b'
MUTED = '#445e71'
PAPER = '#edf3f6'
WHITE = '#ffffff'
GOLD = '#904005'
LOC = {
    'arc': ('Paris, France', 'Arc de Triomphe', 'Nadir pass'),
    'sydney': ('Sydney, Australia', 'Opera House', 'Traverse'),
    'eiffel': ('Paris, France', 'Eiffel Tower', 'Orbit'),
    'cologne': ('Cologne, Germany', 'Cathedral and station', 'Pullback'),
    'liege': ('Liège, Belgium', 'B3 Cultural Centre', 'Cyclist'),
    'brussels': ('Brussels, Belgium', 'Atomium', 'Driving'),
    'lux': ('Luxembourg City', 'Gare Centrale', 'Platform walk')
}
STREET = {
    'liege': 'liege-b3/photo-reference/matched-h3',
    'brussels': 'brussels-atomium/photo-reference/matched-h3-wide',
    'lux': 'luxembourg-gare/photo-reference'
}
STILLS = {'arc': 'arc-de-triomphe', 'sydney': 'sydney-harbour'}


def comparison(key, role):
    # The Cologne Gemini still was conditioned on an incomplete tower.
    if key == 'cologne':
        return frame(key, 'proxy' if role == 'proxy' else 'h3', 60)
    return frame(key, 'still-'+role, 0)
SOURCES = {**ac.CASES, 'cologne': ac.BASE/'cologne-centre-pullback-v2/minimax-h3',
           **{k: ROOT/'street-tours'/v for k,v in STREET.items()}}
FONTDIR = Path(reportlab.__file__).parent/'fonts'
for name, f in [('R','Vera.ttf'),('B','VeraBd.ttf')]:
    pdfmetrics.registerFont(TTFont(name, str(FONTDIR/f)))


def city(key):
    return LOC[key.split('-')[0]]


def frame(key, role, i):
    return TIFF/f'{key}-{role}-{i:03d}.tif'


def master(arr, path):
    Image.fromarray(cv.cvtColor(arr, cv.COLOR_BGR2RGB)).save(path, compression='tiff_lzw')


def extract():
    from grsl_eval import ortho
    rows = []

    def record(key, role, n, source, data, kind, index=''):
        target = frame(key, role, n)
        master(data, target)
        rows.append([target.name, *city(key)[:2], kind, role, index, n/24 if kind=='video' else '',
                     data.shape[1], data.shape[0], source.relative_to(ROOT).as_posix(),
                     hashlib.sha256(source.read_bytes()).hexdigest()])

    for key, folder in SOURCES.items():
        output = {'brussels':'realistic-native.mp4','eiffel-old':'eiffel-orbit-realistic.mp4'}.get(key,'realistic.mp4')
        for role, filename in [('proxy','reference.mp4'),('h3',output)]:
            path = folder/filename
            if role=='proxy' and (folder/'generation.json').exists():
                digest=json.loads((folder/'generation.json').read_text())['reference_sha256']
                assert digest==hashlib.sha256(path.read_bytes()).hexdigest(), key
            video = cv.VideoCapture(str(path))
            assert abs(video.get(cv.CAP_PROP_FPS)-24)<.001, path
            for n in range(max(TIMES)+1):
                ok, pixels=video.read()
                assert ok, path
                if n in TIMES:
                    record(key, role, n, path, pixels, 'video', n)
            video.release()
    for key, name in STILLS.items():
        idx = (REG/f'{name}-matched-frame.txt').read_text().strip()
        for role, suffix in [('proxy','frame-'+idx),('gemini','realistic')]:
            path = REG/(name+'-'+suffix+'.png')
            record(key,'still-'+role,0,path,cv.imread(str(path)), 'single image',idx)
    for role, filename in [('proxy','eiffel-image-reference'),('gemini','gemini-eiffel'),('gpt','gpt-eiffel')]:
        path=ROOT/'eiffel-api-result'/(filename+'.png')
        record('eiffel','still-'+role,0,path,cv.imread(str(path)),'single image')
    camera=json.loads((ac.CASES['arc-new']/'capture.json').read_text())
    for epoch in ['2011-2015','2016-2020']:
        path=REG/'grsl'/(epoch+'.jpg')
        record('arc',epoch,60,path,ortho(cv.imread(str(path)),camera,60),'projected ortho',60)
    with (TIFF/'sources.csv').open('w',newline='',encoding='utf-8-sig') as stream:
        w=csv.writer(stream)
        w.writerow(['file','city','site','source_type','role','frame','seconds','width','height','source','source_sha256'])
        w.writerows(rows)
    print('Masters',len(rows),flush=True)


def label(c,x,y,w,h,s,sz=8,bg=PAPER,fg=INK,font='B',align='center'):
    c.setFillColor(HexColor(bg))
    c.rect(x,y,w,h,stroke=0,fill=1)
    c.setFillColor(HexColor(fg))
    size=min(sz,sz*(w-4)/pdfmetrics.stringWidth(s,font,sz))
    c.setFont(font,size)
    if align=='center':
        c.drawCentredString(x+w/2,y+h*.5-size*.35,s)
    else:
        c.drawString(x+5,y+h*.5-size*.35,s)


def tile(c,path,x,y,w,h,full=False):
    # Fit in the cell without cropping or changing aspect ratio.
    with Image.open(path) as im:
        if not full:
            im.thumbnail((round(w*600/72),round(h*600/72)),Image.Resampling.LANCZOS)
        ratio=min(w/im.width,h/im.height)
        a,b=im.width*ratio,im.height*ratio
        c.drawImage(ImageReader(im),x+(w-a)/2,y+(h-b)/2,width=a,height=b)


def video_grid(c,keys,y,cat):
    gutter=26
    group=160
    for j,key in enumerate(keys):
        x=gutter+j*163
        town,site,shot=city(key)
        tag = ['a','b','c'][j] if cat=='Aerial' else ['d','e','f'][j]
        label(c,x,y+13,group,13,'('+tag+')  '+town.split(',')[0]+'  /  '+site,8.1,NAVY,WHITE)
        label(c,x,y,79.5,12,'Proxy input',7.7)
        label(c,x+80.5,y,79.5,12,'H3  /  '+shot,7.5,'#e0f2ee',TEAL)
    label(c,0,y+13,25,13,cat,7.2,NAVY,WHITE)
    label(c,0,y,25,12,'Time',7.2)
    for i,n in enumerate(TIMES[::2]):
        yy=y-(i+1)*46
        label(c,0,yy,25,45,f'{n/24:.1f} s',7.3)
        for j,key in enumerate(keys):
            for k,role in enumerate(['proxy','h3']):
                tile(c,frame(key,role,n),gutter+j*163+k*80.5,yy,79.5,45)


def print_figures():
    c=Canvas(str(FIG/'sequences.pdf'),pagesize=(512,334),invariant=True)
    c.setTitle('Earth Proxy and MiniMax-H3 | Aerial and street sequences')
    video_grid(c,['arc-new','sydney-new','eiffel-new'],308,'Aerial')
    video_grid(c,list(STREET),138,'Street')
    c.save()
    c=Canvas(str(FIG/'stills.pdf'),pagesize=(512,118),invariant=True)
    c.setTitle('Aerial views | Gemini stills and a MiniMax-H3 frame')
    for j,key in enumerate(['arc','cologne','sydney']):
        town,site,_=city(key)
        label(c,j*171.5,104,169,14,'('+chr(97+j)+')  '+town.split(',')[0]+'  /  '+site,8.3,NAVY,WHITE)
        for k,role in enumerate(['proxy','gemini']):
            x=j*171.5+k*85
            labels = ['Proxy / 2.5 s','H3 / 2.5 s'] if key=='cologne' else ['Proxy input','Gemini output']
            label(c,x,91,84,12,labels[k],7.9, PAPER if not k else '#e0f2ee',INK if not k else TEAL)
            tile(c,comparison(key,role),x,43,84,47.5)
        # Local crops show a feature at greater magnification, with the crop indicated.
        cx,cy={'arc':(.50,.54),'cologne':(.46,.45),'sydney':(.51,.52)}[key]
        for k,role in enumerate(['proxy','gemini']):
            x=j*171.5+k*85
            path=comparison(key,role)
            with Image.open(path) as im:
                w,h=im.size
                frac=.70 if key=='cologne' else .49
                dy=frac*w*41/84/h
                bounds=(cx-frac/2,cy-dy/2,cx+frac/2,cy+dy/2)
                crop=im.crop(tuple(round(v*s) for v,s in zip(bounds,(w,h,w,h))))
                factor=min(84/w,47.5/h)
                for col,lw in [('#142d3b',1.6),('#ffe267',.9)]:
                    c.setLineWidth(lw)
                    c.setStrokeColor(HexColor(col))
                    c.rect(x+42+(bounds[0]-.5)*w*factor,43+23.75+(.5-bounds[3])*h*factor,
                           frac*w*factor,dy*h*factor,stroke=1,fill=0)
                c.drawImage(ImageReader(crop),x,0,width=84,height=41,preserveAspectRatio=True)
    c.save()
    c=Canvas(str(FIG/'arc.pdf'),pagesize=(512,99),invariant=True)
    c.setTitle('Paris | Arc de Triomphe at 2.5 seconds')
    label(c,0,85,512,14,'Paris, France    /    Arc de Triomphe      ·      Nadir pass at 2.5 s',8.8,NAVY,WHITE)
    for j,(text,path) in enumerate([
            ('IGN 2011–2015',frame('arc','2011-2015',60)),
            ('Proxy A',frame('arc-old','proxy',60)),('H3 A',frame('arc-old','h3',60)),
            ('Proxy B',frame('arc-new','proxy',60)),('H3 B',frame('arc-new','h3',60)),
            ('IGN 2016–2020',frame('arc','2016-2020',60))]):
        x=j*85.5
        label(c,x,71,84.5,13,text,8,PAPER,TEAL if 'H3' in text else INK)
        tile(c,path,x,22,84.5,48)
        foot=['Real mosaic','RGB input','No photo','RGB input','With photo','Real mosaic'][j]
        label(c,x,6,84.5,15,foot,7.6,WHITE,MUTED,'R')
    c.save()


def export_tiffs():
    for name in ['sequences','stills','arc','arc-traces']:
        source=(DOC if name=='arc-traces' else FIG)/(name+'.pdf')
        with pymupdf.open(source) as pdf:
            pix=pdf[0].get_pixmap(dpi=600,alpha=False)
            im=Image.frombytes('RGB',(pix.width,pix.height),pix.samples)
            im.save(TIFF/('plate-'+name+'.tif'),compression='tiff_lzw',dpi=(600,600))


def atlas():
    c=Canvas(str(CONTACT),pagesize=(600,930),invariant=True)
    c.setTitle('Vision Earth Model | Visual atlas')
    def head(no,cat,title,sub):
        label(c,22,888,556,21,'VISION EARTH MODEL       /       '+cat.upper(),9,NAVY,WHITE,align='left')
        label(c,529,888,49,21,f'{no:02d} / 12',9,TEAL,WHITE)
        label(c,17,853,560,32,title,18,WHITE,INK,align='left')
        label(c,17,829,560,23,sub,10,WHITE,MUTED,'R','left')
    def foot(s):
        label(c,17,25,563,19,s,9,WHITE,INK,'B','left')
        label(c,17,9,563,14,'Map data © OpenStreetMap contributors   /   OSM2World   ·   Synthetic outputs are not observations.',8,WHITE,MUTED,'R','left')
        c.showPage()
    order=['arc-old','arc-new','sydney-old','sydney-new','eiffel-old','eiffel-new','cologne',*STREET]
    for no,key in enumerate(order,1):
        town,site,shot=city(key)
        run='Run A' if key.endswith('old') else 'Run B' if key.endswith('new') else 'Qualitative example'
        context={'arc-new':'IGN orthophoto','eiffel-new':'historical aerial photo','lux':'platform and train photos','liege':'facade photo'}.get(key,'none')
        head(no,'Street video' if key in STREET else 'Aerial video',town+'   /   '+site,shot+'     ·     '+run+'     ·     Auxiliary photograph: '+context)
        for x,w,t in [(22,39,'Time'),(64,255,'Earth Proxy   /   RGB input'),(323,255,'MiniMax-H3   /   Generated video')]:
            label(c,x,801,w,21,t,10,TEAL if x>320 else PAPER,WHITE if x>320 else INK)
        for j,n in enumerate(TIMES):
            y=653-j*148
            label(c,22,y,39,144,f'{n/24:.1f} s',10)
            for k,role in enumerate(['proxy','h3']):
                tile(c,frame(key,role,n),64+259*k,y,255,144,True)
        foot('Same timestamps at 24 fps   /   Frames 12, 36, 60, 84 and 108   /   Full field of view')
    for no,keys in [(11,['arc','sydney','cologne']),(12,['eiffel','eiffel'])]:
        head(no,'Aerial views','Aerial comparisons   /   '+('Three sites' if no==11 else 'Paris, France'),
             'The Cologne pair shows frame 60 of the pullback. All other pairs show single-image synthesis.' if no==11 else
             'Single-image synthesis from a proxy render. These examples are excluded from the video scores.')
        for i,key in enumerate(keys):
            y=580-255*i if no==11 else 520-i*353
            town,site,_=city(key)
            role='gpt' if no==12 and i==1 else 'gemini'
            top=y+156 if no==11 else y+245
            label(c,22,top+24,556,24,town+'   /   '+site,11,NAVY,WHITE)
            output='MiniMax-H3   /   2.5 s' if key=='cologne' else ('GPT image output' if role=='gpt' else 'Gemini 3.1 Flash Image   /   Output')
            for x,t,fn in [(22,'Earth Proxy   /   Input','proxy'),(302,output,role)]:
                label(c,x,top,276,23,t,10)
                tile(c,comparison(key,fn),x,top-157,276,156,True)
                if no==12:
                    with Image.open(frame(key,'still-'+fn,0)) as im:
                        w,h=im.size
                        crop=im.crop((round(.33*w),round(.26*h),round(.67*w),round(.55*h)))
                        c.drawImage(ImageReader(crop),x,top-291,276,131,preserveAspectRatio=True)
        foot('Bottom panels show a central detail of each view.' if no==12 else 'Earlier proxy versions are retained to show how input geometry affects the output.')
    c.save()


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--reuse',action='store_true',help='Use existing TIFF masters')
    args=parser.parse_args()
    for folder in [TIFF,FIG]:
        folder.mkdir(exist_ok=True)
    if not args.reuse:
        extract()
    print_figures()
    export_tiffs()
    atlas()

