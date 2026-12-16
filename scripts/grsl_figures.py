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
from vem_pairs import KEYS, PAPER_AERIAL, load_pairs, load_stills

ROOT = ac.ROOT
REG = ROOT/'regional-landmarks'
DOC = ROOT/'doc/vem-letter'
FIG = DOC/'figures'
TIFF = DOC/'paired-tiff'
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



def comparison(key, role):
    return frame(key, 'still-'+role, 0)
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

    pairs=load_pairs()
    for key, paths in pairs.items():
        record(key,'photo',0,paths['photo'],cv.imread(str(paths['photo'])),'submitted photograph')
        for role in (r for r in paths if r!='photo'):
            path=paths[role]
            video = cv.VideoCapture(str(path))
            assert abs(video.get(cv.CAP_PROP_FPS)-24)<.001, path
            for n in range(max(TIMES)+1):
                ok, pixels=video.read()
                assert ok, path
                if n in TIMES:
                    record(key, role, n, path, pixels, 'video', n)
            video.release()
    for key,(idx,paths) in load_stills().items():
        for role,path in paths.items():
            record(key,'still-'+role,0,path,cv.imread(str(path)), 'single image',idx)
    camera=json.loads(pairs['arc']['proxy'].with_name('capture.json').read_text())
    for epoch in ['2011-2015','2016-2020']:
        path=REG/'grsl'/(epoch+'.jpg')
        for n in TIMES[::2]:
            record('arc',epoch,n,path,ortho(cv.imread(str(path)),camera,n),'projected ortho',n)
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


def sequence_plate():
    # Figure 2 shows the aerial subset. The online atlas uses all routes in KEYS.
    height = 16 + 75 * len(PAPER_AERIAL)
    c=Canvas(str(FIG/'sequences.pdf'),pagesize=(512,height),invariant=True)
    c.setTitle('Matched aerial observations at 2.5 seconds')
    for j,text in enumerate(['Earth Proxy','Without photo','With photo','Submitted photo']):
        label(c,80+j*108,height-17,107,17,text,8.7,TEAL if j==2 else NAVY,WHITE)
    for i,key in enumerate(PAPER_AERIAL):
        y=75*(len(PAPER_AERIAL)-1-i)
        town,site,motion=city(key)
        label(c,0,y+47,79,26,town.split(',')[0],9,NAVY,WHITE)
        label(c,0,y+23,79,23,site,8.2)
        label(c,0,y+1,79,21,motion,7.8,WHITE,MUTED,'R')
        for j,role in enumerate(('proxy','without','with','photo')):
            tile(c,frame(key,role,0 if role=='photo' else 60),80+j*108,y+1,107,72)
    c.save()


def still_bounds(key,w,h):
    cx,cy={'arc':(.50,.54),'eiffel':(.47,.43),'sydney':(.51,.51)}[key]
    frac=.58 if key=='sydney' else .49
    dy=frac*w*41/84/h
    return (cx-frac/2,cy-dy/2,cx+frac/2,cy+dy/2)


def print_figures():
    # Never reuse a stale proxy or generated master when the still selection changes.
    for key,(_,paths) in load_stills().items():
        for role,source in paths.items():
            if not np.array_equal(cv.imread(str(source)),cv.imread(str(comparison(key,role)))):
                raise ValueError(f'Stale {key} {role} master. Rebuild without --reuse.')
    sequence_plate()
    c=Canvas(str(FIG/'stills.pdf'),pagesize=(512,118),invariant=True)
    c.setTitle('Regional details in three single-image requests')
    for j,key in enumerate(['arc','eiffel','sydney']):
        town,site,_=city(key)
        label(c,j*171.5,104,169,14,'('+chr(97+j)+')  '+town.split(',')[0]+'  /  '+site,8.3,NAVY,WHITE)
        for k,role in enumerate(['proxy','gemini']):
            x=j*171.5+k*85
            labels = ['Proxy input','Gemini output']
            label(c,x,91,84,12,labels[k],7.9, PAPER if not k else '#e0f2ee',INK if not k else TEAL)
            tile(c,comparison(key,role),x,43,84,47.5)
        # Local crops show a feature at greater magnification, with the crop indicated.
        for k,role in enumerate(['proxy','gemini']):
            x=j*171.5+k*85
            path=comparison(key,role)
            with Image.open(path) as im:
                w,h=im.size
                bounds=still_bounds(key,w,h)
                frac,dy=bounds[2]-bounds[0],bounds[3]-bounds[1]
                crop=im.crop(tuple(round(v*s) for v,s in zip(bounds,(w,h,w,h))))
                factor=min(84/w,47.5/h)
                for col,lw in [('#142d3b',1.6),('#ffe267',.9)]:
                    c.setLineWidth(lw)
                    c.setStrokeColor(HexColor(col))
                    c.rect(x+42+(bounds[0]-.5)*w*factor,43+23.75+(.5-bounds[3])*h*factor,
                           frac*w*factor,dy*h*factor,stroke=1,fill=0)
                c.drawImage(ImageReader(crop),x,0,width=84,height=41,preserveAspectRatio=True)
    c.save()
    c=Canvas(str(FIG/'arc.pdf'),pagesize=(512,189),invariant=True)
    c.setTitle('Paris | Arc de Triomphe | Nadir pass')
    label(c,0,172,38,16,'Time',8,NAVY,WHITE)
    for j,h in enumerate(['IGN 2011–2015','Proxy','Without photo','With photo','IGN 2016–2020']):
        label(c,39+j*94.6,172,94,16,h,8.3,TEAL if j==3 else NAVY,WHITE)
    for i,n in enumerate(TIMES[::2]):
        y=115-i*57
        label(c,0,y,38,56,f'{n/24:.1f} s',8.5)
        for j,role in enumerate(('2011-2015','proxy','without','with','2016-2020')):
            tile(c,frame('arc',role,n),39+94.6*j,y,94,56)
    c.save()


def export_tiffs(names=('sequences','stills','arc','arc-traces')):
    for name in names:
        source=(DOC if name=='arc-traces' else FIG)/(name+'.pdf')
        with pymupdf.open(source) as pdf:
            if name=='stills':
                pdf[0].get_pixmap(dpi=288).save(DOC/'regional-details.png')
            pix=pdf[0].get_pixmap(dpi=600,alpha=False)
            im=Image.frombytes('RGB',(pix.width,pix.height),pix.samples)
            im.save(TIFF/('plate-'+name+'.tif'),compression='tiff_lzw',dpi=(600,600))


CREDITS = {
    'cologne':'© Raimond Spekking / CC BY-SA 4.0 via Wikimedia Commons · resized',
    'arc':'IGN France · Géoplateforme · resized overhead orthophoto',
    'sydney':'Dietmar Rabich · Wikimedia Commons · CC BY-SA 4.0 · resized',
    'liege':'Prix de l’architecture et de l’urbanisme de Liège · façade detail',
    'brussels':'Rkieferbaum · Wikimedia Commons · CC BY-SA 4.0 · resized'
}
NOTES={
    'cologne':'Closer view of the twin spires, train shed and Rhine.',
    'arc':'One overhead view supplies road and roof materials.',
    'sydney':'Opposite shore. Use the tiles and podium as visual cues.',
    'liege':'Exterior finishes from a different side of the building.',
    'brussels':'Same rendered frames, different encodes. Left shows the video-only input.'
}


def atlas():
    c=Canvas(str(CONTACT),pagesize=(720,960),invariant=True)
    c.setTitle('Vision Earth Model | Matched observations')
    for i,key in enumerate(KEYS):
        town,site,shot=city(key)
        label(c,20,920,680,21,f'VISION EARTH MODEL     /     {i+1:02d}    ·    {shot.upper()}',10,NAVY,WHITE,align='left')
        tile(c,frame(key,'photo',0),504,780,196,130,True)
        label(c,20,877,478,30,town+'    /    '+site,17,WHITE,INK,align='left')
        label(c,20,844,478,25,'One shared camera sequence. The right output also receives the photo.',10,WHITE,TEAL,align='left')
        label(c,20,818,478,26,NOTES[key],10,WHITE,MUTED,'R','left')
        label(c,20,788,478,24,CREDITS[key],9,WHITE,MUTED,'R','left')
        label(c,504,762,196,17,'Submitted photo',9,PAPER)
        for j,s in enumerate(['Earth Proxy','Without photo','With photo']):
            label(c,68+j*211,733,209,23,s,11,NAVY if j!=2 else TEAL,WHITE)
        for row,n in enumerate(TIMES):
            y=593-row*132
            label(c,20,y,46,126,f'{n/24:.1f} s',10)
            for j,role in enumerate(('proxy','without','with')):
                tile(c,frame(key,role,n),68+j*211,y,209,126,True)
        label(c,20,31,680,19,'MiniMax-H3    /    Same camera path    /    Frame indices 12, 36, 60, 84 and 108 at 24 fps',9,WHITE,INK,align='left')
        label(c,20,12,680,16,'Map data © OpenStreetMap contributors   /   OSM2World   ·   Synthetic outputs may depart from the mapped scene.',8.5,WHITE,MUTED,'R','left')
        c.showPage()
    c.save()
    with pymupdf.open(CONTACT) as full, pymupdf.open() as light:
        for page in full:
            p=light.new_page(width=720,height=960)
            p.insert_image(p.rect,stream=page.get_pixmap(dpi=165).tobytes('jpeg',jpg_quality=92))
        light.save(DOC/'atlas-screen.pdf',deflate=True)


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

