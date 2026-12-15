"""Build a self-contained GitHub Pages site. Export media only, never API logs."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile

import cv2 as cv
import aerial_contours as ac

ROOT = ac.ROOT
DOC = ROOT/'doc/vem-letter'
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
SERIES = {
    'cologne': [('Pullback', ac.BASE/'cologne-centre-pullback-v2/minimax-h3')],
    'arc': [('Run A',ac.CASES['arc-old']),('Run B',ac.CASES['arc-new'])],
    'sydney': [('Run B',ac.CASES['sydney-new']),('Run A',ac.CASES['sydney-old'])],
    'eiffel': [('Run A',ac.CASES['eiffel-old']),('Run B',ac.CASES['eiffel-new'])],
    'liege': [('Cycling',ST/'liege-b3/photo-reference/matched-h3'),
              ('Original',ST/'liege-b3/minimax-h3')],
    'brussels': [('Wide',ST/'brussels-atomium/photo-reference/matched-h3-wide'),
                 ('Original',ST/'brussels-atomium/minimax-h3'),
                 ('Portrait',ST/'brussels-atomium/photo-reference/matched-h3')],
    'luxembourg': [('Walking',ST/'luxembourg-gare/photo-reference')]
}
# A paired run reuses the original video byte for byte. Keep one copy in the archive.
PAIRS = {
    ('cologne','Pullback'):'cologne', ('arc','Run A'):'arc', ('eiffel','Run A'):'eiffel',
    ('sydney','Run A'):'sydney-a', ('sydney','Run B'):'sydney-b', ('brussels','Wide'):'brussels'
}


def submitted_photos(folder, proxy, files, table):
    """Resolve only images from completed requests. Never export the request log."""
    if folder == EF:  # Legacy orbit predates photo conditioning.
        return []
    record = json.loads((folder/'generation.json').read_text(encoding='utf-8'))
    if record['state'] != 'complete' or record['reference_sha256'] != files[table[proxy]]['sha256']:
        raise ValueError(f'Unverified video input in {folder}')
    photos = []
    for ref in record.get('reference_images', []):
        matches = [i for path, i in table.items() if path.name == ref['filename']
                   and files[i]['kind'] == 'image' and files[i]['sha256'] == ref['sha256']]
        if not matches:
            raise ValueError(f'Missing submitted photo in {folder}')
        photos.append(matches[0])
    return photos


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
            entry=dict(site=key,path=src.as_posix(),name=p.name,url=dest.relative_to(OUT).as_posix(),
                       sha256=sha,size=p.stat().st_size,kind={'mp4':'video','mkv':'data'}.get(ext[1:],'image'),
                       archived=archived)
            table[p]=len(files)
            files.append(entry)
    sites=[]
    for key,(label,place,motion,coords) in LOCATIONS.items():
        versions=[]
        candidates=[]
        for title,original in SERIES[key]:
            a=original/'reference.mp4'
            pair_folder=PAIRS.get((key,title))
            if pair_folder:
                guided=REG/'photo-pairs'/pair_folder
                if (guided/'realistic.mp4').exists():
                    candidates.append((title,guided,a))
            candidates.append((title,original,a))
        for title,p,a in candidates:
            b=p/('realistic-native.mp4' if p.name=='matched-h3-wide' else 'eiffel-orbit-realistic.mp4' if p==EF else 'realistic.mp4')
            photos=submitted_photos(p,a,files,table)
            if 'photo-pairs' in p.parts and not photos:
                raise ValueError(f'No verified reference photo for {p}')
            pair=[table[a],table[b]]
            for index in pair:
                entry=files[index]
                if 'poster' in entry:
                    continue
                cap=cv.VideoCapture(str(ROOT/entry['path']))
                assert abs(cap.get(5)-24)<.001 and cap.get(7)>=120
                cap.set(1,60)
                ok,img=cap.read()
                assert ok
                cap.release()
                poster='media/'+entry['sha256'][:24]+'-60.jpg'
                assert cv.imwrite(str(OUT/poster),img,[cv.IMWRITE_JPEG_QUALITY,94])
                entry['poster']=poster
            versions.append(dict(label=title,pair=pair,photos=photos,baseline=not photos))
        sites.append(dict(key=key,label=label,place=place,motion=motion,coords=coords,versions=versions))
    stills=[('eiffel','Gemini',EF/'eiffel-image-reference.png',EF/'gemini-eiffel.png'),
            ('eiffel','GPT',EF/'eiffel-image-reference.png',EF/'gpt-eiffel.png')]
    for key,stem in [('arc','arc-de-triomphe'),('sydney','sydney-harbour')]:
        idx=(REG/(stem+'-matched-frame.txt')).read_text().strip()
        stills.append((key,'Gemini',REG/(stem+'-frame-'+idx+'.png'),REG/(stem+'-realistic.png')))
    data=dict(files=files,sites=sites,stills=[dict(key=k,model=m,pair=[table[a],table[b]]) for k,m,a,b in stills])
    (OUT/'gallery.js').write_text('window.VEM='+json.dumps(data,ensure_ascii=False)+';',encoding='utf-8')
    (OUT/'manifest.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    html=(SITE/'index.html').read_text(encoding='utf-8')
    for f in ['style.css','app.js','gallery.js']:
        if f!='gallery.js':
            shutil.copyfile(SITE/f,OUT/f)
        html=html.replace(f'"{f}"',f'"{f}?v={digest(OUT/f)[:12]}"')
    (OUT/'index.html').write_text(html,encoding='utf-8')
    for f in ['main.pdf','atlas-screen.pdf']:
        shutil.copyfile(DOC/f,OUT/f)
    wanted={e[k] for e in files for k in ('url','poster') if k in e}
    assert wanted=={p.relative_to(OUT).as_posix() for p in media.iterdir()}, 'Use an empty build directory if originals changed'
    print('Originals',len(files),'unique',len(set(e['sha256'] for e in files)),'size',sum(p.stat().st_size for p in OUT.rglob('*') if p.is_file()))


def package():
    paths=sorted(p for p in OUT.rglob('*') if p.is_file())
    assert sum(p.stat().st_size for p in paths)<10**9
    assert all(p.stat().st_size<100*1024**2 for p in paths)
    allowed={'app.js','gallery.js','index.html','style.css','main.pdf','atlas-screen.pdf','manifest.json','.nojekyll'}
    data=json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))
    allowed.update(e[k] for e in data['files'] for k in ('url','poster') if k in e)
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

