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
    for degree in range(-15,165,30):
        angle=math.radians(degree)
        length=min(49/abs(math.cos(angle)),31.5/abs(math.sin(angle)))
        x,y=length*math.cos(angle),length*math.sin(angle)
        line([(49-x,118.5-y),(49+x,118.5+y)],white,4.6)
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
    # Instances added by the scene program. The mapped base stays fixed.
    box(14,-2,8,4,4,'#ffa73b','#db7421','#bd5120')
    box(16,-1.8,4,3.6,5.7,'#ffce79','#305268','#305268')
    arrow([uv(23,0,4),uv(31,0,4)],coral,False,3)
    for x,y in [(-4,-17),(-4,-22)]:
        a,b=uv(x,y,2.4)
        line([(a,b),(a,b+5)],navy,1.65)
        dot(a,b+6.2,1.45,coral)
    # Camera path, pose and view cone.
    line([(184,141),(157,115)],teal,.75,True)
    line([(184,141),(191,109)],teal,.75,True)
    arrow([(151,151),(181,148),(216,143)],teal,True,3.2)
    for p in [(155,150.6),(201,145.1)]:
        dot(*p,1.4,teal)
    c.saveState()
    c.translate(185,147)
    c.rotate(-105)
    rect(-6,-3.3,10,6.6,navy)
    poly([(4,1.5),(8,3.5),(8,-3.5),(4,-1.5)],navy)
    dot(-2,0,1.4,white)
    c.restoreState()


def scene(x,y,rich):
    """Nadir view of the same radial junction in the two rendering styles."""
    c.saveState()
    c.translate(x,y)
    clip=c.beginPath()
    clip.rect(0,0,109,63)
    c.clipPath(clip,stroke=0,fill=0)
    rect(0,0,109,63,'#c7c2b0' if rich else '#aaa9a0')
    c.translate(54.5,31.5)
    c.rotate(-15)
    asphalt='#626c75' if rich else '#60666b'
    # Six avenues with planted edges and city blocks between them.
    for i in range(12):
        c.saveState()
        c.rotate(30*i)
        rect(18,-5,52,10,asphalt)
        if rich:
            line([(18,0),(72,0)],'#eee1bd',.48,True)
            for y0 in [-4.9,4.9]:
                line([(18,y0),(70,y0)],'#f1e0c6',.45)
        for j in range(24,62,5):
            if rich:
                dot(j+.7,6.5,1.75,'#495e4a')
                dot(j,6.8,1.55,'#728d59')
            else:
                dot(j,6.8,1.6,'#45a35d')
        c.rotate(15)
        for j,(a,b,w) in enumerate([(24,34,2.2),(36,47,5),(49,64,8)]):
            if rich:
                rect(a+1,-w-1,b-a,2*w,'#857c70')
                rect(a,-w,b-a,2*w,['#e6dfcd','#aaa7a4','#d4bcaa'][(i+j)%3])
                line([(a,.2),(b,.2)],'#8f877f',.65)
                for k in range(a+2,b,3):
                    rect(k,.8,1,.9,'#74787e')
            else:
                rect(a,-w,b-a,2*w,'#b64636')
        c.restoreState()
    dot(0,0,21,asphalt)
    # The same two vehicles in the color proxy and synthesis diagram.
    for angle,col in [(12,'#f79427'),(160,'#2a83b1')]:
        c.saveState()
        c.rotate(angle)
        rect(15,-3,4,6,col)
        rect(15.5,-1.4,3,2.8,'#284354')
        if not rich:
            arrow([(17,4),(14.6,9)],'#ffe8a3',False,2.9)
        c.restoreState()
    if rich:
        for r in (14,17.5,20.5):
            c.setStrokeColor(HexColor('#e8e2c7'))
            c.setLineWidth(.36)
            c.setDash(1.5,1.7)
            c.circle(0,0,r,stroke=1,fill=0)
        c.setDash()
        for angle,col in [(75,'#fafaf2'),(231,'#f1f2ea'),(280,'#344655')]:
            c.saveState()
            c.rotate(angle)
            rect(14.9,-1.65,1.7,3.3,col)
            c.restoreState()
    dot(0,0,12.2,'#e5d7bb' if rich else '#79b86a')
    if rich:
        poly([(-8,4),(8,4),(13,-2),(13,-8),(-3,-8),(-8,-4)],'#95866f')
    rect(-8,-4,16,8,'#f2e7cd' if rich else '#ececeb')
    if rich:
        rect(-7,-3,14,6,'#cdc1a6')
        for x0 in (-6,-4,-2,0,2,4,6):
            rect(x0,-2.5,.6,5,'#f0e5cb')
    c.restoreState()


def overview():
    # Use the same plain titles as the corresponding subsections in main.tex.
    for x,title in [(115,'Earth Proxy construction'),
                    (312.5,'Color rendering'),
                    (448,'Image and video synthesis')]:
        label(x,174,title,8.8,navy,True,True)
    for x,sub in [(49,'OpenStreetMap (OSM)'),(174,'Scene via OSM2World'),
                  (312.5,'Frame or sequence'),(461.5,'Texture and lighting')]:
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
    label(7,61,'Scene programming',8.7,teal,True)
    label(7,49.5,'Coding agent adds actors,',7.65,ink)
    label(7,39,'sets paths and directs camera',7.65,ink)
    arrow([(129,73),(129,86),(142,95)],teal)
    rect(151,34,145,39,paper)
    label(158,61,'Proxy annotations',8.7,navy,True)
    label(158,49.5,'Actor tracks and boxes',7.65,ink)
    label(158,39,'Depth and semantic maps',7.65,ink)
    dot(243,118,1.6,navy)
    arrow([(243,117),(243,74)],navy)
    rect(301,34,215,39,'#fff2de')
    label(310,58,'Photo retrieval',8.7,gold,True)
    label(310,43,'Match site and viewpoint',7.9,ink)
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
    for x in (172,344):
        line([(x,2),(x,22)],'#a9bcc6',.7)
    for x,title,detail in [
            (86,'Geographic appearance','Compare with a held-out orthophoto'),
            (258,'Contour preservation','Compare edges with the proxy'),
            (430,'Temporal order','Forward and reversed sequences')]:
        label(x,15,title,8.5,teal,True,True)
        label(x,3,detail,7.5,ink,False,True)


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
