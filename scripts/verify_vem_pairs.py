"""Check that the site, paper frame masters and published statistics use one selection."""
import csv
import json
import math
from statistics import mean
import cv2 as cv
import numpy as np
from vem_pairs import load_pairs, ROOT, KEYS, ROLES, digest


def rows(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


def verify():
    pairs=load_pairs()
    web=ROOT/'target/vem-pages'
    paper=ROOT/'doc/vem-letter'
    tiff=paper/'paired-tiff'
    data=ROOT/'regional-landmarks/grsl/paired'
    manifest=json.loads((web/'manifest.json').read_text(encoding='utf8'))
    selected={s['key']:s['pair'] for s in manifest['sites'] if 'pair' in s}
    assert tuple(selected)==KEYS
    sources=rows(tiff/'sources.csv')
    summary=rows(data/'summary.csv')
    assert len(summary)==2*len(KEYS)
    text=(paper/'main.tex').read_text(encoding='utf8')
    for key in KEYS:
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
            assert ' & '.join(f'{v*100:.2f}' for v in values) in text
        print(key,'OK')
    for f in ['main.pdf','atlas-screen.pdf']:
        assert digest(paper/f)==digest(web/f)
    appearance=rows(data/'appearance.csv')
    for role in ['proxy','without','with']:
        values=[mean(float(r[role+k]) for r in appearance) for k in ('','_reverse','_later')]
        assert ' & '.join(f'{v:.3f}'[1:] for v in values) in text
    print('All paired media, TIFF samples and clip means agree.')


if __name__=='__main__':
    verify()
