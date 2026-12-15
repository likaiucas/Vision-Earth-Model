"""Generate the VEM overview with vector primitives and a 600 dpi TIFF plate."""
import math
from pathlib import Path

import pymupdf
import reportlab
from PIL import Image
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

DOC = Path(__file__).resolve().parents[1]/'doc/vem-letter'
PDF = DOC/'figures/vem-overview.pdf'
TIFF = DOC/'paired-tiff/plate-vem-overview.tif'
W, H = 516, 184
navy, ink, muted = '#102e43', '#19384a', '#38566a'
teal, gold, paper, white = '#006964', '#934509', '#edf3f6', '#ffffff'
coral = '#d65324'


def fill(color):
    c.setFillColor(HexColor(color))


def rect(x,y,w,h,color):
    fill(color)
    c.rect(x,y,w,h,fill=1,stroke=0)


def dot(x,y,r,col):
    fill(col)
    c.circle(x,y,r,fill=1,stroke=0)


def poly(pts,col):
    p=c.beginPath()
    p.moveTo(*pts[0])
    for v in pts[1:]:
        p.lineTo(*v)
    p.close()
    fill(col)
    c.drawPath(p,fill=1,stroke=0)


def line(pts,col=navy,lw=1,dash=False):
    c.setStrokeColor(HexColor(col))
    c.setLineWidth(lw)
    if dash:
        c.setDash(2.4,2)
    c.lines([(*a,*b) for a,b in zip(pts,pts[1:])])
    c.setDash()


def arrow(pts,col=navy,dash=False,sz=4.2):
    x,y=pts[-1]
    a,b=pts[-2]
    theta=math.atan2(y-b,x-a)
    u,v=math.cos(theta)*sz,math.sin(theta)*sz
    line(pts[:-1]+[(x-u*.62,y-v*.62)],col,1.3,dash)
    poly([(x,y),(x-u-v*.58,y-v+u*.58),(x-u+v*.58,y-v-u*.58)],col)


def label(x,y,s,sz=8,col=ink,bold=False,center=False):
    font='VEMBold' if bold else 'VEM'
    c.setFont(font,sz)
    fill(col)
    (c.drawCentredString if center else c.drawString)(x,y,s)


def plan():
    rect(0,87,98,63,'#e2efea')
    for x,y,w,h in [(0,87,33,15),(69,133,29,17),(0,129,30,21),(69,87,29,19)]:
        rect(x,y,w,h,'#b5daba')
    for x,y,w,h in [(4,92,20,9),(7,105,19,8),(19,130,12,16),(35,134,9,14),
                    (3,131,12,12),(54,132,13,14),(76,123,18,10),(77,137,17,9),
                    (68,90,10,17),(82,94,12,12),(33,89,8,11),(54,90,9,11)]:
        rect(x,y,w,h,'#94abb6')
        rect(x+1,y+1,w-2,h-2,'#c5d5dc')
    for x,y in [(49,31),(24,-31),(49,-3)]:
        line([(49-x,118.5-y),(49+x,118.5+y)],white,5.6)
        line([(49-x,118.5-y),(49+x,118.5+y)],'#a3b7c1',.45)
    dot(49,118.5,15,white)
    dot(49,118.5,10.5,'#93c5aa')
    rect(42.5,115,13,7,teal)
    for x,y in [(42.5,115),(55.5,115),(42.5,122),(55.5,122)]:
        dot(x,y,1.5,navy)
        dot(x,y,.75,white)


def city():
    def uv(x,y,z=0):
        return 174+(x-y)*.95,114+(x+y)*.44+z
    def plane(x,y,w,d,z,col):
        poly([uv(x,y,z),uv(x+w,y,z),uv(x+w,y+d,z),uv(x,y+d,z)],col)
    def box(x,y,w,d,h,top='#d6e3e8',left='#91afbe',right='#548299'):
        for p,q,color in [((x,y),(x+w,y),right),((x,y),(x,y+d),left)]:
            poly([uv(*p),uv(*q),uv(*q,h),uv(*p,h)],color)
        plane(x,y,w,d,h,top)
    box(-30,-30,60,60,2,'#d4e8df','#719d98','#608982')
    plane(-3,-30,6,60,2.1,'#7793a0')
    plane(-30,-3,60,6,2.1,'#7793a0')
    for r,col in [(13,'#7793a0'),(9,'#aad6ad')]:
        poly([uv(r*math.sin(i*math.pi/20),r*math.cos(i*math.pi/20),2.2) for i in range(40)],col)
    for x,y,w,d,h in [(12,15,11,10,12),(5,16,5,9,7),(-22,14,10,12,9),
                         (-26,5,12,7,8),(13,6,14,7,7),(14,-16,10,9,11),
                         (6,-25,6,10,6),(-23,-21,10,13,7),(-11,-24,6,9,6)]:
        box(x,y,w,d,h)
    for x in [-6,2]:
        box(x,-3,4,6,14,'#ffbf86','#ec9760','#bd5b38')
    poly([uv(-6,-3,12),uv(6,-3,12),uv(6,-3,16),uv(-6,-3,16)],'#bd5b38')
    plane(-6,-3,12,6,16,'#ffca9c')
    for x,y in [(9,-11),(11,-14),(17,-23),(-11,9),(-14,6),(-8,15)]:
        a,b=uv(x,y,4)
        dot(a,b,2.6,'#579875')
    # Camera path, pose and view cone.
    line([(202,104),(185,123)],teal,.85,True)
    line([(202,104),(172,109)],teal,.85,True)
    arrow([(226,93),(208,101),(187,111)],teal,True,3.2)
    for p in [(225,93.5),(217,97)]:
        dot(*p,1.4,teal)
    c.saveState()
    c.translate(206,102)
    c.rotate(155)
    rect(-6,-3.3,10,6.6,navy)
    poly([(4,1.5),(8,3.5),(8,-3.5),(4,-1.5)],navy)
    dot(-2,0,1.4,white)
    c.restoreState()


def scene(x,y,rich):
    """One framing in flat proxy colors and in illustrated output materials."""
    c.saveState()
    c.translate(x,y)
    clip=c.beginPath()
    clip.rect(0,0,109,63)
    c.clipPath(clip,stroke=0,fill=0)
    rect(0,0,109,63,'#bbdeee' if rich else '#d1e7ee')
    if rich:
        for px,py in [(14,52),(79,45)]:
            for a,b,r in [(0,0,2.6),(4,1,3.5),(8,0,2)]:
                dot(px+a,py+b,r,'#f2f9fa')
    rect(0,0,109,21,'#89af73' if rich else '#58b178')
    for i,(a,w,h) in enumerate([(0,13,24),(13,17,18),(30,9,13),(71,13,12),(84,14,18),(98,13,25)]):
        rect(a,20,w,h,(['#deccb0','#eadcc9','#c3b198'][i%3] if rich else '#c2c9cc'))
        rect(a,20+h,w,2,'#667584' if rich else '#c54d3c')
        if rich:
            for m in range(a+2,a+w-1,4):
                for n in range(23,19+h,5):
                    rect(m,n,1.5,2.5,'#798995')
    poly([(3,0),(45,22),(64,22),(106,0)],'#65717a' if rich else '#767e85')
    for a,b in [(45,3),(64,106)]:
        line([(a,22),(b,0)],'#e0d4b9' if rich else '#c7d1d5',1.1)
    if rich:
        for k in [0,7,13]:
            line([(54,k),(54,k+3.3)],'#faf0d6',.8)
    for a,b,r in [(33,25,4),(24,25,6),(12,26,8),(74,25,4),(84,25,6),(98,26,8)]:
        rect(a-1,b-r-6,2,r+4,'#614c39')
        if rich:
            dot(a,b+1,r,'#365f4b')
            dot(a-1,b+3,r*.89,'#54865c')
            dot(a-3,b+5,r*.6,'#77a563')
        else:
            rect(a-r,b-r*.7,r*2,r*1.85,'#208054')
    # Arch and two piers.
    dark='#9e866e' if rich else '#a8755c'
    stone='#edd6b3' if rich else '#efae72'
    poly([(64,19),(70,22),(70,44),(64,47)],dark)
    p=c.beginPath()
    p.moveTo(40,19);p.lineTo(46,19);p.lineTo(46,29)
    p.curveTo(46,37,58,37,58,29)
    p.lineTo(58,19);p.lineTo(65,19);p.lineTo(65,46);p.lineTo(40,46);p.close()
    fill(stone)
    c.drawPath(p,stroke=0,fill=1)
    rect(39,45,27,2,dark)
    if rich:
        rect(39,40,27,1.2,dark)
        rect(39,43,27,.5,white)
        for a in [40,58]:
            rect(a-1,19,8,2,dark)
            rect(a,30,6,1,dark)
            rect(a+1.7,23,2.4,5,'#bb9874')
        for a in range(41,65,3):
            rect(a,41.4,1.5,.8,dark)
    for a,b,scale,body in [(43,8,1,'#146497'),(64,14,.62,'#bd4a2d')]:
        c.saveState()
        c.translate(a,b)
        c.scale(scale,scale)
        for dx in [-8,5]:
            rect(dx,-2,3,4,navy)
        poly([(-9,0),(-9,5),(-6,10),(6,10),(9,5),(9,0)],body)
        rect(-6,5.5,12,3.5,navy)
        if rich:
            rect(-7,6,13,2,'#7aadc5')
            rect(-8,2,3,1.6,'#ffb272')
            rect(5,2,3,1.6,'#ffb272')
            rect(-2,1,4,1.6,white)
        c.restoreState()
    c.restoreState()

def overview():
    for x,title,sub in [(49,'Map data','OpenStreetMap'),
                        (174,'Earth Proxy','3D scene via OSM2World'),
                        (312.5,'RGB rendering','Frame or sequence'),
                        (461.5,'Image or video','Gemini or MiniMax-H3')]:
        label(x,174,title,10.1,navy,True,True)
        label(x,161,sub,8.1,muted,False,True)
    plan()
    city()
    scene(258,87,False)
    scene(407,87,True)
    arrow([(101,118),(122,118)])
    arrow([(231,118),(255,118)])
    arrow([(370,118),(404,118)])
    label(386.5,126,'Prompt',7.3,navy,True,True)
    # Program -> scene.  Annotations leave the renderer along their own branch.
    rect(0,34,146,39,'#e1f2ee')
    label(8,58,'Observation program',8.7,teal,True)
    label(8,43,'Camera path and actor motion',8.0,ink)
    arrow([(129,73),(129,86),(142,95)],teal)
    rect(151,34,145,39,paper)
    label(159,58,'Proxy annotations',8.7,navy,True)
    label(159,43,'Depth, labels and trajectories',8,ink)
    dot(243,118,1.6,navy)
    arrow([(243,117),(243,74)],navy)
    rect(301,34,215,39,'#fff2de')
    label(310,58,'Retrieval agent',8.7,gold,True)
    label(310,43,'Check site identity and viewpoint',7.9,ink)
    # Small stack of candidate images.
    rect(473,45,28,21,'#be975e')
    rect(476,41,29,22,white)
    c.saveState()
    crop=c.beginPath()
    crop.rect(478,43,25,18)
    c.clipPath(crop,stroke=0,fill=0)
    c.translate(490,52)
    c.scale(.46,.46)
    scene(-53,-34,True)
    c.restoreState()
    arrow([(387,73),(387,115.5)],gold,True,4)
    label(391,78,'Optional site photo',7.5,gold,True)
    line([(0,26),(516,26)],'#a9bcc6',.7)
    label(0,10,'Geometry',8.6,teal,True)
    label(54,10,'CPS compares output and proxy contours',7.8,ink)
    line([(236,5),(236,20)],'#a9bcc6',.7)
    label(246,10,'Appearance',8.6,teal,True)
    label(310,10,'LPIPS compares output and held-out imagery',7.8,ink)


def build():
    global c
    for name,f in [('VEM','Vera.ttf'),('VEMBold','VeraBd.ttf')]:
        pdfmetrics.registerFont(TTFont(name,str(Path(reportlab.__file__).parent/'fonts'/f)))
    PDF.parent.mkdir(exist_ok=True,parents=True)
    TIFF.parent.mkdir(exist_ok=True,parents=True)
    c=Canvas(str(PDF),pagesize=(W,H),invariant=True)
    c.setTitle('Vision Earth Model | From an Earth Proxy to virtual observations')
    c.setAuthor('Vision Earth Model')
    overview()
    c.save()
    with pymupdf.open(PDF) as fig:
        page=fig[0]
        assert not page.get_images()
        assert len(page.get_drawings())>150
        pix=page.get_pixmap(dpi=600,alpha=False)
        Image.frombytes('RGB',(pix.width,pix.height),pix.samples).save(
            TIFF,compression='tiff_lzw',dpi=(600,600))
        print(PDF, TIFF, pix.width, pix.height)


if __name__=='__main__':
    build()
