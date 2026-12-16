"""Check that the site, paper frame masters and published statistics use one selection."""
import csv
import json
import math
from statistics import mean
import cv2 as cv
import numpy as np
from vem_pairs import load_pairs, ROOT, KEYS, PAPER_AERIAL, ROLES, digest


def rows(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


def verify_annotations(site,files,web):
    data=site['labels']
    assets={}
    for ext in ('json','mp4','jpg'):
        url,version=data[ext].split('?v=')
        assets[ext]=web/url
        assert version==digest(web/url)[:12]
    raw=json.loads(assets['json'].read_text(encoding='utf8'))
    proxy=files[data['rgb'] if 'rgb' in data else site['pair']['proxy']]
    assert data['proxy_sha256']==raw['proxy_sha256']==proxy['sha256']
    fps=24 if data['kind']=='aerial' else 12
    assert raw['fps']==fps and len(raw['frames'])==5*fps
    assert raw['display_to_source']==[i*fps//24 for i in range(120)]
    if fps==24:
        assert raw['files']['reference.mp4']==proxy['sha256']
        for name in ('semantic','depth'):
            entry=files[data[name]]
            assert entry['sha256']==raw['files'][entry['name']]
            assert entry['site']==site['key'] and digest(web/entry['url'])==entry['sha256']
    assert cv.imread(str(assets['jpg'])).shape==(360,1920,3)
    preview=cv.VideoCapture(str(assets['mp4']))
    original=cv.VideoCapture(str(web/proxy['url']))
    try:
        assert abs(preview.get(cv.CAP_PROP_FPS)-24)<.001
        for i in range(120):
            ok,row=preview.read()
            valid,rgb=original.read()
            assert ok and valid and row.shape==(360,1920,3)
            assert cv.norm(row[:,:640],rgb,cv.NORM_L1)/rgb.size<6
        assert not preview.read()[0]
    finally:
        original.release()
        preview.release()


def verify_overview(pdf):
    """Check the printed Fig. 1 headings and the links to their actual subsections."""
    import pymupdf
    with pymupdf.open(pdf) as doc:
        first=doc[0]
        links={link['nameddest']:link for link in first.get_links()
               if link.get('nameddest','').startswith('subsection.')}
        toc=doc.get_toc()
        for number,roman,count in [(2,'II',6),(3,'III',3)]:
            for i in range(1,count+1):
                letter=chr(64+i)
                link=links[f'subsection.{number}.{i}']
                target=doc[link['page']]
                prefix=roman+'-'+letter+' '
                lines=[' '.join(s.split()) for s in first.get_text(clip=link['from']).splitlines()]
                title,=[s[len(prefix):] for s in lines if s.startswith(prefix)]
                assert [2,title,target.number+1] in toc, (prefix,title)
                assert target.search_for(f'{letter}. {title}'), (prefix,title)
        print('All nine Figure 1 headings match their links, bookmarks and subsections.')


def verify():
    pairs=load_pairs()
    web=ROOT/'target/vem-pages'
    paper=ROOT/'doc/vem-letter'
    verify_overview(paper/'main.pdf')
    tiff=paper/'paired-tiff'
    data=ROOT/'regional-landmarks/grsl/paired'
    manifest=json.loads((web/'manifest.json').read_text(encoding='utf8'))
    selected={s['key']:s['pair'] for s in manifest['sites'] if 'pair' in s}
    assert tuple(selected)==KEYS
    orbit=next(s for s in manifest['sites'] if s['key']=='eiffel')
    assert 'scores' not in orbit and 'pair' not in orbit
    assert orbit['orbit']['proxy']!=orbit['orbit']['proxy_with']
    verify_annotations(orbit,manifest['files'],web)
    sources=rows(tiff/'sources.csv')
    summary=rows(data/'summary.csv')
    assert len(summary)==2*len(KEYS)
    text=(paper/'main.tex').read_text(encoding='utf8')
    for key in KEYS:
        verify_annotations(next(s for s in manifest['sites'] if s['key']==key),manifest['files'],web)
        assert set(selected[key])==set(pairs[key])
        for role,path in pairs[key].items():
            entry=manifest['files'][selected[key][role]]
            assert entry['site']==key and entry['path']==path.relative_to(ROOT).as_posix()
            assert digest(web/entry['url'])==entry['sha256']==digest(path)
            masters=[r for r in sources if r['role']==role and r['file'].startswith(key+'-')]
            assert all(r['source_sha256']==entry['sha256'] and r['source']==entry['path'] for r in masters)
            if role=='photo':
                assert len(masters)==1 and np.array_equal(cv.imread(str(path)),cv.imread(str(tiff/masters[0]['file'])))
                continue
            v=cv.VideoCapture(str(path))
            assert [int(r['frame']) for r in masters]==[12,36,60,84,108]
            for r in masters:
                v.set(cv.CAP_PROP_POS_FRAMES,int(r['frame']))
                ok,img=v.read()
                assert ok and np.array_equal(img,cv.imread(str(tiff/r['file'])))
            v.release()
            if role in ('proxy','proxy_with'):
                continue
            result,=[r for r in summary if r['site']==key and r['condition']==role]
            stream=rows(data/f'{key}-{role}.csv')
            assert [int(r['frame']) for r in stream]==list(range(120))
            cols=['raw','control','adjusted_cps','reverse']
            values=[mean(float(r[k]) for r in stream) for k in cols]
            assert all(math.isclose(float(result[k]),x) for k,x in zip(cols,values))
            site=next(s for s in manifest['sites'] if s['key']==key)
            assert site['scores'][role]==round(100*values[2],2)
            values.append(values[2]-values[3])
            line = ' & '.join(f'{v*100:.2f}' for v in values)
            assert (line in text)==(key in PAPER_AERIAL)
        print(key,'OK')
    shifts=[r for r in rows(data/'offsets.csv') if r['site'] in PAPER_AERIAL]
    for metric in ('raw','adjusted'):
        values=[]
        for dx in (0,4,8,16,32):
            points={(r['site'],int(r['frame'])):float(r[metric]) for r in shifts if int(r['dx'])==dx}
            assert set(points)=={(key,i) for key in PAPER_AERIAL for i in (12,36,60,84,108)}
            if values:
                assert all(value<=prev[k]+1e-8 for k,value in points.items())
            prev=points
            values.append(mean(points.values()))
        assert ' & '.join(f'{v*100:.1f}' for v in values) in text
    for f in ['main.pdf','atlas-screen.pdf']:
        assert digest(paper/f)==digest(web/f)
    appearance=rows(data/'appearance.csv')
    for role in ['proxy','without','with']:
        values=[mean(float(r[role+k]) for r in appearance) for k in ('','_reverse','_later')]
        assert ' & '.join(f'{v:.3f}'[1:] for v in values) in text
    print('All paired media, TIFF samples and clip means agree.')


if __name__=='__main__':
    verify()
