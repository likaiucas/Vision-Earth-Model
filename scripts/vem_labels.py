"""Render synchronized label previews and the paper plate from recorded proxy passes."""
import json
import subprocess
from pathlib import Path

import cv2 as cv
import imageio_ffmpeg
import numpy as np
import pymupdf
import reportlab
from PIL import Image
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from vem_pairs import ROOT, digest, load_pairs

OUT = ROOT / 'target/vem-pages/labels'
DOC = ROOT / 'doc/vem-letter'
AERIAL = {
    'cologne': ('cologne-centre-pullback-v2', 150, 920),
    'arc': ('arc-de-triomphe-nadir-v2', 345, 396),
    'sydney': ('sydney-harbour-preserved-coverage', 198, 1022),
}
TOURS = {'liege': 'liege-b3', 'brussels': 'brussels-atomium'}
CLASSES = dict(Building='e0614d', Road='f6cc5f', Rail='af80ed', Water='3a8bdd',
               Vegetation='51b369', Paved='adadad', Terrain='7e664d', Other='ededed',
               Background='000000')
# Each cyclist and bicycle share a world anchor but have separate 2-D boxes.
TRACKS = {
    'brussels': [('vehicle-01','Lead car'), ('car-02','Oncoming car'),
                 ('person-02','Walker 2'), ('person-03','Walker 3')],
    'liege': [('rider-01','Rider 1'), ('cyclist-02','Rider 2'),
              ('person-02','Walker 2'), ('person-03','Walker 3')],
}
COLORS = ['54ebf5','ffb339','f998dc','b9ef6b']


def rgb(code):
    return tuple(bytes.fromhex(code)[::-1])


def frames(path, fps=24, depth=False):
    cap = cv.VideoCapture(str(path))
    try:
        if abs(cap.get(cv.CAP_PROP_FPS)-fps) > .001:
            raise ValueError(path)
        if depth:
            cap.set(cv.CAP_PROP_CONVERT_RGB, 0)
        for i in range(5*fps):
            ok, im = cap.read()
            if not ok or im.shape[:2] != (360,640) or depth and im.dtype != np.uint16:
                raise ValueError((path,i))
            yield im
        if cap.read()[0]:
            raise ValueError(f'Extra frames in {path}')
    finally:
        cap.release()


def small(im):
    return cv.resize(im,(160,90),interpolation=cv.INTER_AREA)


def projection(key, meta, i, image):
    boxes = image.copy()
    tracks = np.full_like(image,rgb('102e43'))
    ids = {name: n for n,(name,_) in enumerate(TRACKS[key])}
    ids.update({'bicycle-01':0, 'cyclist-02-bike':1})
    for name, actor in meta['frames'][i]['actors'].items():
        box = actor['bbox_2d_xyxy_px']
        if not box:
            continue
        x,y,u,v = np.rint(box).astype(int)
        for width,color in [(6,(9,22,26)), (3,rgb(COLORS[ids[name]]))]:
            cv.rectangle(boxes,(x,y),(u,v),color,width,cv.LINE_AA)
    def text(s, x, y, scale=.76):
        cv.putText(tracks,s,(x,y),cv.FONT_HERSHEY_SIMPLEX,scale,(242,248,252),2,cv.LINE_AA)
    def line(a,b,color='335063',width=1):
        cv.line(tracks,a,b,rgb(color),width,cv.LINE_AA)
    traces = np.array([[[p['position_xyz_m'][j] for j in (0,2)] for p in meta['trajectories'][name]]
                       for name,_ in TRACKS[key]])
    center = (traces.min((0,1))+traces.max((0,1)))/2
    scale = min(318/max(np.ptp(traces[:,:,0]),1),286/max(np.ptp(traces[:,:,1]),1))
    # Equal metric scales. Geographic north is up.
    pts = np.rint((traces-center)*[scale,-scale]+[194,178]).astype(np.int32)
    for x in range(24,380,42):
        line((x,15),(x,342))
    for y in range(20,346,42):
        line((16,y),(372,y))
    text('N',29,51)
    cv.arrowedLine(tracks,(38,103),(38,64),rgb('e0f4f8'),2,tipLength=.28)
    for n, (_,label) in enumerate(TRACKS[key]):
        col = rgb(COLORS[n])
        trace = pts[n]
        for j in range(0,59,4):
            cv.line(tracks,trace[j],trace[min(j+2,59)],col,2,cv.LINE_AA)
        cv.polylines(tracks,[trace[:i+1]],False,col,5,cv.LINE_AA)
        for r,c in [(12,rgb('102e43')),(9,col),(4,(255,255,255))]:
            cv.circle(tracks,trace[i],r,c,-1,cv.LINE_AA)
        cv.circle(tracks,(407,60+59*n),8,col,-1,cv.LINE_AA)
        text(label,428,68+59*n)
    unit = 5 if key=='liege' else 10
    end = 407+round(scale*unit)
    for x in (407,end):
        line((x,291),(x,311),'ffffff',3)
    line((407,301),(end,301),'ffffff',3)
    text(f'{unit} m',end+14,309)
    return boxes,tracks


def make(key, proxy, table):
    aerial = key in AERIAL
    info = {'kind':'aerial' if aerial else 'street','proxy_sha256':digest(proxy)}
    if aerial:
        name,lo,hi = AERIAL[key]
        src = ROOT/'regional-landmarks/aerial-regression/verified'/name
        meta = json.loads((src/'capture.json').read_text())
        submitted = json.loads(proxy.with_name('capture.json').read_text())
        for field in ('source_sha256','projection_origin_lat_lon','intrinsics','frames','lod',
                      'fps','resolution','depth','surface_only'):
            if meta[field]!=submitted[field]:
                raise ValueError((key,field))
        assert submitted['reference_sha256']==info['proxy_sha256']
        assert digest(src/'reference.mp4')==meta['reference_sha256']
        assert meta['depth']=={'kind':'camera_axis_z','meters_per_unit':.1,'background':65535}
        source = src/'reference.mp4'
        raw = {f:meta[f] for f in ('source_sha256','projection_origin_lat_lon','intrinsics','frames',
                                    'lod','fps','resolution','depth','world_coordinates')}
        raw['semantic_rgb_hex'] = CLASSES
        if table is not None:
            info.update(limits=[lo,hi], classes=CLASSES, semantic=table[src/'semantics.mkv'],
                        depth=table[src/'depth.mkv'])
        layers = zip(frames(src/'semantics.mkv'),frames(src/'depth.mkv',depth=True),strict=True)
    else:
        src = ROOT/'street-tours'/TOURS[key]/'tour'
        source = src/'street-tour.mp4'
        meta = json.loads((src/'annotations.json').read_text())
        assert meta['fps']==12 and len(meta['frames'])==60 and meta['resolution']==[640,360]
        raw = {f:meta[f] for f in ('coordinates','projection_origin_lat_lon','frames','trajectories',
                                    'camera_intrinsics','resolution','fps','bbox_2d','static_objects')}
        for i,frame in enumerate(raw['frames']):
            assert i==frame['frame_index'] and abs(frame['time_s']-i/12)<1e-6
            for actor,a in frame['actors'].items():
                assert a['position_xyz_m']==meta['trajectories'][actor][i]['position_xyz_m']
    source_frames = [small(im) for im in frames(source,raw['fps'])]
    raw.update(display_fps=24, proxy_sha256=info['proxy_sha256'], source_sha256_rgb=digest(source),
               display_to_source=[i*raw['fps']//24 for i in range(120)])
    target = OUT/(key+'.mp4')
    encoder = [imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-y','-f','rawvideo','-pix_fmt','bgr24',
               '-s','1920x360','-r','24','-i','-','-an','-c:v','libx264','-threads','4',
               '-g','12','-crf','15','-pix_fmt','yuv420p','-movflags','+faststart',str(target)]
    with subprocess.Popen(encoder,stdin=subprocess.PIPE) as proc:
        with proc.stdin:
            for i, image in enumerate(frames(proxy)):
                n = raw['display_to_source'][i]
                thumb = small(image)
                errors = [cv.norm(thumb,other,cv.NORM_L1)/thumb.size for other in source_frames]
                if np.argmin(errors)!=n or errors[n]>6:
                    raise ValueError((key,i,n,min(errors)))
                if aerial:
                    a,z = next(layers)
                    values = np.clip((z.astype(float)*.1-lo)*255/(hi-lo),0,255).astype('uint8')
                    b = cv.applyColorMap(values,cv.COLORMAP_VIRIDIS)
                    b[z==65535]=0
                else:
                    a,b = projection(key,meta,n,image)
                row = np.hstack([image,a,b])
                proc.stdin.write(row.tobytes())
                if i==60:
                    snapshot = a.copy(),b.copy()
                    cv.imwrite(str(OUT/(key+'.jpg')),row,[cv.IMWRITE_JPEG_QUALITY,96])
        if proc.wait():
            raise RuntimeError(encoder[0])
    if aerial:
        assert next(layers,None) is None
    (OUT/(key+'.json')).write_text(json.dumps(raw,separators=(',',':')),encoding='utf8')
    for ext in ['mp4','json','jpg']:
        info[ext]='labels/'+key+'.'+ext+'?v='+digest(OUT/(key+'.'+ext))[:12]
    print(key, '120 frame matches',target.stat().st_size,flush=True)
    return info,snapshot


def plate(images):
    pdf = DOC/'figures/labels.pdf'
    pdf.parent.mkdir(exist_ok=True,parents=True)
    tiff = DOC/'paired-tiff/plate-labels.tif'
    tiff.parent.mkdir(exist_ok=True,parents=True)
    pdfmetrics.registerFont(TTFont('VeraBold',str(Path(reportlab.__file__).parent/'fonts/VeraBd.ttf')))
    c = Canvas(str(pdf),pagesize=(516,99),invariant=True)
    c.setTitle('Synchronized Earth Proxy outputs at 2.50 s')
    c.setAuthor('Vision Earth Model')
    for j,(city,heads) in enumerate([('Paris   /   Arc de Triomphe',['Semantic classes','Axial depth']),
                                    ('Brussels   /   Atomium',['Projected boxes','Actor tracks'])]):
        x0 = 259*j
        c.setFillColor(HexColor('#102e43' if not j else '#006964'))
        c.rect(x0,86,257,13,stroke=0,fill=1)
        c.setFillColor(HexColor('#ffffff'))
        c.setFont('VeraBold',8.6)
        c.drawCentredString(x0+128.5,89.5,city)
        for k,im in enumerate(images[['arc','brussels'][j]]):
            x = x0+129.5*k
            c.setFillColor(HexColor('#e5f0f3'))
            c.rect(x,72,127.5,13,stroke=0,fill=1)
            c.setFillColor(HexColor('#102e43'))
            c.setFont('VeraBold',8.1)
            c.drawCentredString(x+63.75,75.5,heads[k])
            c.drawImage(ImageReader(Image.fromarray(im[:,:,::-1])),x,0,width=127.5,height=71.72)
    c.save()
    with pymupdf.open(pdf) as doc:
        pix=doc[0].get_pixmap(dpi=600)
        Image.frombytes('RGB',(pix.width,pix.height),pix.samples).save(tiff,dpi=(600,600),compression='tiff_lzw')


def build(pairs, table):
    OUT.mkdir(exist_ok=True,parents=True)
    data,images = {},{}
    for key,pair in pairs.items():
        data[key],images[key]=make(key,pair['proxy'],table)
    plate(images)
    return data


if __name__=='__main__':
    build(load_pairs(),None)
