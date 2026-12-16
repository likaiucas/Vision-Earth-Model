"""Shared, single-pair release manifest for the gallery, figures and measurements."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = Path(__file__).with_suffix('.json')
PAPER_AERIAL = ('cologne','arc','sydney')
KEYS = (*PAPER_AERIAL,'liege','brussels')
ROLES = ('proxy','without','with','photo')


def proxy_role(paths, condition):
    return 'proxy_with' if condition=='with' and 'proxy_with' in paths else 'proxy'


def check_brussels_frames(paths):
    """Both 24 Hz encodes must map to the same 60 source frames, twice each."""
    import cv2 as cv
    import numpy as np
    def samples(path, fps):
        cap=cv.VideoCapture(str(path))
        frames=[]
        try:
            if abs(cap.get(cv.CAP_PROP_FPS)-fps)>.001:
                raise ValueError(f'Unexpected frame rate: {path}')
            while True:
                ok, image=cap.read()
                if not ok:
                    break
                if image.shape[:2] != (360,640):
                    raise ValueError(f'Unexpected resolution: {path}')
                frames.append(cv.resize(image,(160,90),interpolation=cv.INTER_AREA))
        finally:
            cap.release()
        if len(frames)!=fps*5:
            raise ValueError(f'Wrong number of frames: {path}')
        return frames
    source=samples(ROOT/'street-tours/brussels-atomium/tour/street-tour.mp4',12)
    for role in ('proxy','proxy_with'):
        for i,frame in enumerate(samples(paths[role],24)):
            nearest=np.argmin([cv.norm(frame,f,cv.NORM_L1) for f in source])
            if nearest!=i//2:
                raise ValueError(f'Brussels {role} frame {i} matches source {nearest}')


def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def load_pairs(receipts=True):
    doc = json.loads(SPEC.read_text(encoding='utf-8'))
    if tuple(doc) != KEYS:
        raise ValueError('Unexpected selection of sites')
    pairs = {}
    seen = set()
    for key, items in doc.items():
        roles=ROLES+('proxy_with',) if key=='brussels' else ROLES
        if set(items) != set(roles):
            raise ValueError(f'{key}: incomplete pair')
        paths = {}
        for role in roles:
            path = ROOT/items[role]['path']
            if not path.resolve().is_relative_to(ROOT) or digest(path) != items[role]['sha256']:
                raise ValueError(f'{key}: wrong {role} file')
            paths[role] = path
        if key=='brussels':
            check_brussels_frames(paths)
        if paths['with'].samefile(paths['without']) or items['with']['sha256']==items['without']['sha256']:
            raise ValueError(f'{key}: duplicate output')
        if receipts:
            for role in ('with','without'):
                folder = paths[role].parent
                record = json.loads((folder/'generation.json').read_text(encoding='utf-8'))
                photos = record.get('reference_images', [])
                expected = [items['photo']['sha256']] if role=='with' else []
                if (record['state']!='complete' or record['reference_sha256'] != items[proxy_role(paths,role)]['sha256']
                        or record.get('output_sha256',items[role]['sha256'])!=items[role]['sha256']
                        or [p['sha256'] for p in photos] != expected or record['task_id'] in seen):
                    raise ValueError(f'{key}: inconsistent {role} submission')
                seen.add(record['task_id'])
                query = folder/'generation-query-response.json'
                if not query.exists():
                    query = ROOT/'target/vem-h3-inputs'/folder.name/query.name
                if query.exists():
                    reply = json.loads(query.read_text(encoding='utf-8'))
                    task = reply.get('task',reply)
                    if task['id'] != record['task_id'] or task['status'] != 'succeeded':
                        raise ValueError(f'{key}: wrong {role} task')
        pairs[key] = paths
    return pairs


def load_stills():
    """Use the exact same input/output files in the gallery and the paper."""
    spec=json.loads(SPEC.with_name('vem_stills.json').read_text(encoding='utf8'))
    result={}
    for site,entry in spec.items():
        paths={}
        for role,item in entry.items():
            if role=='frame':
                continue
            path=ROOT/item['path']
            if not path.resolve().is_relative_to(ROOT) or digest(path)!=item['sha256']:
                raise ValueError(f'{site}: wrong still {role}')
            paths[role]=path
        if site=='sydney':
            capture=json.loads(paths.pop('capture').read_text(encoding='utf8'))
            paths.pop('semantic')
            if (not capture['surface_only'] or capture['lod']!=4
                    or capture['input_sha256']!=entry['proxy']['sha256']
                    or capture['output_sha256']!=entry['gemini']['sha256']
                    or capture['poses'][int(entry['frame'])-1]['image']!=paths['proxy'].name
                    or capture['model']!='gemini-3.1-flash-image'):
                raise ValueError('Sydney still does not match the surface-only submission')
        result[site]=(entry['frame'],paths)
    return result
