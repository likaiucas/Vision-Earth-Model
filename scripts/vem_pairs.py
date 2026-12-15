"""Shared, single-pair release manifest for the gallery, figures and measurements."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = Path(__file__).with_suffix('.json')
KEYS = ('cologne','arc','sydney','liege','brussels')
ROLES = ('proxy','without','with','photo')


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
        if set(items) != set(ROLES):
            raise ValueError(f'{key}: incomplete pair')
        paths = {}
        for role in ROLES:
            path = ROOT/items[role]['path']
            if not path.resolve().is_relative_to(ROOT) or digest(path) != items[role]['sha256']:
                raise ValueError(f'{key}: wrong {role} file')
            paths[role] = path
        if paths['with'].samefile(paths['without']) or items['with']['sha256']==items['without']['sha256']:
            raise ValueError(f'{key}: duplicate output')
        if receipts:
            for role in ('with','without'):
                folder = paths[role].parent
                record = json.loads((folder/'generation.json').read_text(encoding='utf-8'))
                photos = record.get('reference_images', [])
                expected = [items['photo']['sha256']] if role=='with' else []
                if (record['state']!='complete' or record['reference_sha256'] != items['proxy']['sha256']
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
