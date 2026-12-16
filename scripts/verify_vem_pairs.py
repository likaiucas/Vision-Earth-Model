"""Check that the site, paper frame masters and published statistics use one selection."""
import csv
import json
import math
from statistics import mean
import cv2 as cv
import numpy as np
from vem_pairs import load_pairs, load_stills, ROOT, KEYS, PAPER_AERIAL, ROLES, digest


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
    """Verify that Fig. 1 repeats the subsection names as plain text."""
    import pymupdf
    with pymupdf.open(pdf) as doc:
        first=doc[0]
        top=first.search_for('Project gallery')[0].y1
        bottom=first.search_for('Fig. 1.')[0].y0
        area=pymupdf.Rect(0,top,first.rect.width,bottom)
        assert not any(area.intersects(link['from']) for link in first.get_links())
        lines=first.get_text(clip=area).splitlines()
        section=0
        count=0
        for level,title,page in doc.get_toc():
            if level==1:
                section+=1
            if level==2 and section in (2,3):
                assert lines.count(title)==1, title
                assert doc[page-1].search_for(title), title
                count+=1
        assert count==9
        print('All nine Figure 1 titles match the subsections and have no link overlays.')


def verify_flight_edit(pdf):
    import pymupdf
    from vem_flight_edit import flight_pair, measure, ARC_MAP
    from vem_labels import flight_views
    folder=ROOT/'doc/vem-letter/arc-edit'
    record=json.loads((folder/'pair.json').read_text())
    name='arc-de-triomphe-nadir-v2-trajectory.json'
    trajectory=ROOT/'examples/aerial'/name
    if not trajectory.exists():
        trajectory=ROOT/'regional-landmarks/aerial-regression/verified'/name
    program=json.loads(trajectory.read_text(encoding='utf-8-sig'))
    assert record['osm_sha256']==ARC_MAP
    assert list(flight_pair(program))==record['poses']
    assert record['fov_y']==program['fov_y']
    stats=measure(folder)
    assert stats==record['measurements']
    with pymupdf.open(pdf) as doc:
        assert doc[0].search_for('Scene programming')
        assert doc[0].search_for('coding agent')
        assert any(link.get('uri','').endswith('/vem-project/#events')
                   for page in doc for link in page.get_links())
        page,=[p for p in doc if p.search_for('Descending flight')]
        # The reported measurements may follow the figure on another page.
        text=' '.join(word for p in doc for word in p.get_text().split())
        a,b=stats
        assert f"{a['area_px']} to {b['area_px']} pixels" in text
        assert f"{a['median_depth_m']:g} to {b['median_depth_m']:g} m" in text
        assert f"{b['area_px']/a['area_px']:.2f}" in text
        assert f"{(a['median_depth_m']/b['median_depth_m'])**2:.2f}" in text
        # Compare all six uncompressed panels under the two Arc row headers.
        for label,views in zip(('Level flight','Descending flight'),flight_views(),strict=True):
            y=page.search_for(label)[0].y1
            panels=sorted((im for im in page.get_image_info(xrefs=True)
                           if im['bbox'][0]<300 and y<im['bbox'][1]<y+25),
                          key=lambda im: im['bbox'][0])
            for im,view in zip(panels,views,strict=True):
                pixels=pymupdf.Pixmap(doc,im['xref'])
                assert pixels.samples==view[:,:,::-1].tobytes()
    print('Flight edit, measurements and both RGB, semantic and depth triplets agree.')


def verify_paper_stills(pdf,stills):
    """Check the final PDF pixels, including the enlargements, against each selected source."""
    import pymupdf
    from PIL import Image
    from grsl_figures import still_bounds

    with pymupdf.open(pdf) as doc:
        page,=[page for page in doc if len(page.search_for('Gemini output'))>=3]
        images=page.get_image_info(xrefs=True)
        for site,city in [('arc','Arc de Triomphe'),('eiffel','Eiffel Tower'),('sydney','Opera House')]:
            heading,=[b for b in page.get_text('blocks') if city in b[4] and b[4].startswith('(')]
            x=(heading[0]+heading[2])/2
            cells=[im for im in images if im['bbox'][1]>heading[3] and abs((im['bbox'][0]+im['bbox'][2])/2-x)<80]
            assert len(cells)==4, (site,len(cells))
            cells.sort(key=lambda im:im['bbox'][1])
            cells=[im for row in (cells[:2],cells[2:]) for im in sorted(row,key=lambda cell:cell['bbox'][0])]
            for i,cell in enumerate(cells):
                role=('proxy','gemini')[i%2]
                pixels=pymupdf.Pixmap(doc,cell['xref'])
                with Image.open(stills[site][1][role]) as src:
                    expected=src.convert('RGB')
                    if i<2:
                        expected.thumbnail((700,396),Image.Resampling.LANCZOS)
                    else:
                        w,h=expected.size
                        bounds=still_bounds(site,w,h)
                        expected=expected.crop(tuple(round(v*z) for v,z in zip(bounds,(w,h,w,h))))
                    assert expected.size==(pixels.width,pixels.height) and expected.tobytes()==pixels.samples, (site,role,i)
    print('Figure 4 full views and insets match the submitted proxies and Gemini results.')


def verify_station(manifest,web):
    from street_tour import camera_track
    item=manifest['station']
    verify_annotations(item,manifest['files'],web)
    meta=json.loads((web/item['labels']['json'].split('?')[0]).read_text(encoding='utf8'))
    route=item['program']
    src=ROOT/'street-tours/luxembourg-gare'
    assert route==json.loads((src/'route.json').read_text(encoding='utf8'))
    assert meta['source_sha256_rgb']==digest(src/'tour/street-tour.mp4')
    train,=[a for a in route['traffic'] if a['mode']=='train']
    assert (train['speed_mps'],train['end_speed_mps'])==(4.8,0)
    expected={'walker-01','person-02','person-03','train-01'}
    assert set(meta['trajectories'])==expected
    for frame,pose in zip(meta['frames'],camera_track(route,60),strict=True):
        assert math.isclose(frame['camera']['eye_xyz_m'][1],pose[1],abs_tol=1e-6)
        assert set(frame['actors'])==expected
        for key,actor in frame['actors'].items():
            assert actor['position_xyz_m']==meta['trajectories'][key][frame['frame_index']]['position_xyz_m']
            assert len(actor['bbox_2d_xyxy_px'])==4 and len(actor['bbox_world_xyzxyz_m'])==6
    print('Station program, four actors, tracked camera and 120 preview frames agree.')


def verify():
    pairs=load_pairs()
    web=ROOT/'target/vem-pages'
    paper=ROOT/'doc/vem-letter'
    verify_overview(paper/'main.pdf')
    verify_flight_edit(paper/'main.pdf')
    tiff=paper/'paired-tiff'
    data=ROOT/'regional-landmarks/grsl/paired'
    manifest=json.loads((web/'manifest.json').read_text(encoding='utf8'))
    verify_station(manifest,web)
    selected={s['key']:s['pair'] for s in manifest['sites'] if 'pair' in s}
    assert tuple(selected)==KEYS
    orbit=next(s for s in manifest['sites'] if s['key']=='eiffel')
    assert 'scores' not in orbit and 'pair' not in orbit
    assert orbit['orbit']['proxy']!=orbit['orbit']['proxy_with']
    verify_annotations(orbit,manifest['files'],web)
    sources=rows(tiff/'sources.csv')
    stills=load_stills()
    verify_paper_stills(paper/'main.pdf',stills)
    revision=f"VEM-{digest(paper/'main.pdf')[:12]}.pdf"
    assert revision in (web/'index.html').read_text(encoding='utf8')
    assert digest(web/revision)==digest(paper/'main.pdf')
    expected={(site,role) for site,(_,paths) in stills.items() for role in paths if role!='proxy'}
    for item in manifest['stills']:
        site,model=item['key'],item['model'].lower()
        expected.remove((site,model))
        idx,paths=stills[site]
        for role,file_id in zip(('proxy',model),item['pair'],strict=True):
            asset=manifest['files'][file_id]
            row,=[r for r in sources if r['file']==f'{site}-still-{role}-000.tif']
            assert not asset['archived'] and idx==row['frame']
            assert row['source']==asset['path']==paths[role].relative_to(ROOT).as_posix()
            assert row['source_sha256']==asset['sha256']==digest(web/asset['url'])==digest(paths[role])
            assert np.array_equal(cv.imread(str(tiff/row['file'])),cv.imread(str(paths[role])))
    assert not expected
    # This crop is wholly in the harbour for the original 250-degree camera pose.
    # The old renderer drew two carriageways across it.
    spec=json.loads((ROOT/'scripts/vem_stills.json').read_text(encoding='utf8'))['sydney']
    labels=cv.imread(str(ROOT/spec['semantic']['path']))
    rgb=cv.imread(str(stills['sydney'][1]['proxy']))
    assert labels.shape==rgb.shape==(540,960,3)
    assert np.all(labels[380:,:380]==[221,139,58]) and np.all(rgb[380:,:380]==rgb[380,0])
    print('All still pairs match the TIFFs. Sydney tunnel corridor is water.')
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
