"""Build a self-contained GitHub Pages site. Export media only, never API logs."""
import argparse
import csv
import hashlib
import json
import shutil
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile

import cv2 as cv
import aerial_contours as ac
from vem_pairs import load_pairs, load_stills
import vem_labels

ROOT = ac.ROOT
DOC = ROOT/'doc/vem-letter'
DOCUMENTS = {
    'main.pdf': DOC/'main.pdf',
    'atlas-screen.pdf': DOC/'atlas-screen.pdf',
    'vem-overview.pdf': DOC/'figures/vem-overview.pdf',
    'vem-overview.tif': DOC/'paired-tiff/plate-vem-overview.tif',
}
SITE = ROOT/'doc/vem-pages'
OUT = ROOT/'target/vem-pages'
REG = ROOT/'regional-landmarks'
ST = ROOT/'street-tours'
EF = ROOT/'eiffel-api-result'
LOCATIONS = {
    'cologne': ('Cologne Cathedral', 'Cologne, Germany', 'Pullback', '50.94° N  6.96° E'),
    'arc': ('Arc de Triomphe', 'Paris, France', 'Nadir pass', '48.87° N  2.30° E'),
    'sydney': ('Sydney Opera House', 'Sydney, Australia', 'Harbour traverse', '33.86° S  151.22° E'),
    'eiffel': ('Eiffel Tower', 'Paris, France', 'Orbit', '48.86° N  2.29° E'),
    'liege': ('B3 Cultural Centre','Liège, Belgium','Cycling','50.64° N  5.59° E'),
    'brussels': ('Atomium','Brussels, Belgium','Driving','50.89° N  4.34° E'),
    'luxembourg': ('Gare Centrale','Luxembourg City','Platform walk','49.60° N  6.13° E')
}
def location(path):
    s=path.as_posix().lower()
    for key in LOCATIONS:
        if key in s and (key!='eiffel' or 'cologne' not in s and 'sydney' not in s):
            return key
    if 'grsl/' in s:
        return 'eiffel' if 'tower' in s else 'arc'
    return 'other'


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def publish_paper(html):
    """Keep main.pdf for existing links and use a distinct download name per revision."""
    source=OUT/'main.pdf'
    filename=f'VEM-{digest(source)[:12]}.pdf'
    shutil.copyfile(source,OUT/filename)
    return html.replace('"main.pdf"',f'"{filename}"')


def station_event(table):
    """The station has one proxy, with no paired generator comparison."""
    root=ST/'luxembourg-gare'
    proxy=root/'photo-reference/reference.mp4'
    meta=json.loads((root/'tour/annotations.json').read_text())
    route=json.loads((root/'route.json').read_text(encoding='utf8'))
    if meta['route']!=route:
        raise ValueError('The station program does not match the recording')
    labels,_=vem_labels.make('luxembourg',proxy,table)
    labels['rgb']=table[proxy]
    return dict(labels=labels,program=route)


def build():
    media=OUT/'media'
    media.mkdir(parents=True,exist_ok=True)
    (OUT/'.nojekyll').touch()
    files=[]
    table={}
    for folder in (REG,EF,ST):
        for p in sorted(folder.rglob('*')):
            ext=p.suffix.lower()
            if ext not in ['.jpg','.jpeg','.png','.mp4','.mkv'] or not p.is_file():
                continue
            if p.is_symlink() or not p.resolve().is_relative_to(folder.resolve()):
                raise ValueError(p)
            src=p.relative_to(ROOT)
            key=location(src)
            sha=digest(p)
            dest=media/(sha[:24]+ext)
            if not dest.exists():
                shutil.copyfile(p,dest)
            if digest(dest)!=sha:
                raise ValueError(dest)
            archived=(key=='cologne' and 'photo-pairs' not in src.parts and p.name!='cologne-dom.jpg'
                      and ('verified' not in src.parts or 'cologne-centre-pullback-v2' not in src.parts))
            if key=='sydney' and (p.name.startswith('sydney-harbour-frame-') or
                                  p.name in {'sydney-harbour-realistic.png','sydney-harbour-flight-realistic.mp4',
                                             'sydney-harbour-flight-reference.mp4','sydney-reference.png','sydney-realistic.png'}):
                archived=True
            entry=dict(site=key,path=src.as_posix(),name=p.name,url=dest.relative_to(OUT).as_posix(),
                       sha256=sha,size=p.stat().st_size,kind={'mp4':'video','mkv':'data'}.get(ext[1:],'image'),
                       archived=archived)
            table[p]=len(files)
            files.append(entry)
    sites=[]
    pairs=load_pairs()
    annotations=vem_labels.build(pairs,table)
    with (REG/'grsl/paired/summary.csv').open(newline='') as stream:
        scores={(r['site'],r['condition']):round(float(r['adjusted_cps'])*100,2)
                for r in csv.DictReader(stream)}
    for key,(label,place,motion,coords) in LOCATIONS.items():
        site=dict(key=key,label=label,place=place,motion=motion,coords=coords)
        if key=='eiffel':
            archive=vem_labels.orbit_files()
            site['orbit']={role:table[p] for role,p in archive.items()}
            site['labels']=annotations[key]
        if key in pairs:
            site['labels']=annotations[key]
            site['pair']={role:table[p] for role,p in pairs[key].items()}
            site['scores']={role:scores[key,role] for role in ('without','with')}
        if key in pairs or key=='eiffel':
            inputs=site.get('pair') or site['orbit']
            for role in (('proxy','with','without','proxy_with') if key=='eiffel' else ('proxy','with','without')):
                entry=files[inputs[role]]
                cap=cv.VideoCapture(str(ROOT/entry['path']))
                assert abs(cap.get(5)-24)<.001 and cap.get(7)>=120
                cap.set(1,60)
                ok,img=cap.read()
                assert ok
                cap.release()
                poster='media/'+entry['sha256'][:24]+'-60.jpg'
                assert cv.imwrite(str(OUT/poster),img,[cv.IMWRITE_JPEG_QUALITY,94])
                entry['poster']=poster
        sites.append(site)
    stills=[(key,model,paths['proxy'],paths[role])
            for key,(_,paths) in load_stills().items()
            for role,model in [('gemini','Gemini'),('gpt','GPT')] if role in paths]
    data=dict(files=files,sites=sites,stills=[dict(key=k,model=m,pair=[table[a],table[b]]) for k,m,a,b in stills])
    data["station"]=station_event(table)
    (OUT/'gallery.js').write_text('window.VEM='+json.dumps(data,ensure_ascii=False)+';',encoding='utf-8')
    (OUT/'manifest.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    html=(SITE/'index.html').read_text(encoding='utf-8')
    for f in ['style.css','app.js','gallery.js']:
        if f!='gallery.js':
            shutil.copyfile(SITE/f,OUT/f)
        html=html.replace(f'"{f}"',f'"{f}?v={digest(OUT/f)[:12]}"')
    for f, source in DOCUMENTS.items():
        shutil.copyfile(source,OUT/f)
        if f=='main.pdf':
            html=publish_paper(html)
        else:
            html=html.replace(f'"{f}"',f'"{f}?v={digest(OUT/f)[:12]}"')
    (OUT/'index.html').write_text(html,encoding='utf-8')
    wanted={e[k] for e in files for k in ('url','poster') if k in e}
    for path in media.glob('*-60.jpg'):
        if path.relative_to(OUT).as_posix() not in wanted and len(path.name)==31:
            path.unlink()  # obsolete generated preview only
    assert wanted=={p.relative_to(OUT).as_posix() for p in media.iterdir()}, 'Use an empty build directory if originals changed'
    print('Originals',len(files),'unique',len(set(e['sha256'] for e in files)),'size',sum(p.stat().st_size for p in OUT.rglob('*') if p.is_file()))


def package():
    revision=f"VEM-{digest(OUT/'main.pdf')[:12]}.pdf"
    # Keep prior downloads out of the current offline bundle.
    paths=sorted(p for p in OUT.rglob('*') if p.is_file()
                 and (not p.match('VEM-????????????.pdf') or p.name==revision))
    assert sum(p.stat().st_size for p in paths)<10**9
    assert all(p.stat().st_size<100*1024**2 for p in paths)
    allowed={'app.js','gallery.js','index.html','style.css','manifest.json','.nojekyll',revision,*DOCUMENTS}
    data=json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))
    allowed.update(e[k] for e in data['files'] for k in ('url','poster') if k in e)
    allowed.update(s['labels'][ext].split('?')[0] for s in data['sites'] if 'labels' in s
                   for ext in ('mp4','jpg','json'))
    allowed.update(data["station"]["labels"][ext].split("?")[0] for ext in ("mp4","jpg","json"))
    assert allowed=={p.relative_to(OUT).as_posix() for p in paths}
    archive=ROOT/'target/vem-github-pages.zip'
    with ZipFile(archive,'w',ZIP_STORED) as z:
        for path in paths:
            z.write(path,path.relative_to(OUT))
    with ZipFile(archive) as z:
        assert z.testzip() is None
    print(archive,archive.stat().st_size)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--zip',action='store_true')
    args=parser.parse_args()
    build()
    if args.zip:
        package()

