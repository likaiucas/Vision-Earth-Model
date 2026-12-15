"""Evaluate the six archived observations without a generation request."""
import csv
import hashlib
import json
import math
from pathlib import Path

import cv2 as cv
import lpips
import numpy as np
import torch

import aerial_contours as cps
from grsl_ortho import OUT, BOUNDS, YEARS

DOC = cps.ROOT / 'doc/vem-letter'
SYDNEY = cps.NEW.parent / 'reference-skill-validation/sydney-detail.jpg'
SIZE = (320, 180)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def image(path):
    im = cv.imread(str(path))
    if im is None:
        raise ValueError(path)
    return im


def ortho(im, capture, i):
    """Reproject the IGN mosaic to the Arc camera using the local y=0 plane."""
    intr = capture['intrinsics']
    f = capture['frames'][i]
    pos = np.array(f['eye_xyz'])
    forward = np.array(f['look_at_xyz']) - pos
    forward /= np.linalg.norm(forward)
    right = np.cross(f['up_xyz'], forward)
    right /= np.linalg.norm(right)
    up = np.cross(forward, right)
    lat, lon = np.radians(capture['projection_origin_lat_lon'])
    center = 6378137 * np.array([lon, np.arcsinh(np.tan(lat))])
    corners = np.float32([[0, 0], [639, 0], [639, 359], [0, 359]])
    source = []
    for u, v in corners.astype(float):
        ray = (forward + right * ((u+.5-intr['cx'])/intr['fx'])
               - up * ((v+.5-intr['cy'])/intr['fy']))
        ground = pos - pos[1] / ray[1] * ray
        x, y = center + ground[[0, 2]] / math.cos(lat)
        x0, y0, x1, y1 = BOUNDS
        a = (x-x0)/(x1-x0)*im.shape[1]-.5
        b = (y1-y)/(y1-y0)*im.shape[0]-.5
        if not (0 <= a < im.shape[1]-1 and 0 <= b < im.shape[0]-1):
            raise ValueError('Arc footprint exceeds mosaic')
        source.append([a, b])
    return cv.warpPerspective(im, cv.getPerspectiveTransform(np.float32(source), corners), (640, 360))


def resize(im):
    return cv.resize(im, SIZE, interpolation=cv.INTER_AREA)


def inputs(name, p):
    files = [p/'reference.mp4', p/('eiffel-orbit-realistic.mp4' if name == 'eiffel-old' else 'realistic.mp4')]
    if name.startswith('arc'):
        cap = p/'capture.json'
        if not cap.exists():
            cap = p.parent/'capture.json'
        files.extend([cap] + [OUT/(y+'.jpg') for y in YEARS])
    else:
        files.append(SYDNEY if name.startswith('sydney') else OUT/'tower-2011-2015.jpg')
    return files


def references(files):
    if len(files) == 5:
        camera = json.loads(files[2].read_text())
        for path in files[3:]:
            mosaic = image(path)
            yield [resize(ortho(mosaic, camera, i)) for i in range(120)]
    else:
        im = image(files[2])
        h, w = im.shape[:2]
        height = round(w*9/16)
        assert h >= height
        start = (h-height)//2
        yield [resize(im[start:start+height])] * 120


def read_stream(path):
    stream = cv.VideoCapture(str(path))
    if abs(stream.get(cv.CAP_PROP_FPS)-24) > .001:
        raise ValueError(path)
    frames = []
    for i in range(120):
        ok, im = stream.read()
        if not ok:
            raise ValueError((path, i))
        frames.append(resize(im))
    stream.release()
    return frames


def tensor(images):
    bgr = np.stack(images)
    return torch.from_numpy(bgr[..., ::-1].copy()).permute(0, 3, 1, 2).float()/127.5-1


@torch.inference_mode()
def evaluate():
    torch.set_num_threads(4)
    cv.setNumThreads(1)
    model = lpips.LPIPS(net='squeeze', version='0.1').eval()

    def distance(a, b):
        values = []
        for i in range(0, len(a), 8):
            values.extend(model(tensor(a[i:i+8]), tensor(b[i:i+8])).flatten().tolist())
        return np.array(values)

    summaries, hashes, strips = [], {}, []
    for name, p in cps.CASES.items():
        files = inputs(name, p)
        proxy, gen = map(read_stream, files[:2])
        ref, *extra = references(files)
        assert abs(distance(ref[:1], ref[:1])[0]) < 1e-6
        cols = dict(proxy=distance(proxy, ref), generated=distance(gen, ref))
        if extra:
            cols['later'] = distance(gen, extra[0])
            cols['reverse'] = distance(gen, ref[::-1])
            cols['real_pair'] = distance(extra[0], ref)
            cols['real_reverse'] = distance(extra[0], ref[::-1])
            strips.extend(np.hstack([ref[i], proxy[i], gen[i], extra[0][i]]) for i in [12,60,108])
        controls = cps.OUT/(name+'.csv')
        with controls.open() as f:
            rows = list(csv.DictReader(f))
        assert [int(r['frame']) for r in rows] == list(range(120))
        for k, arr in cols.items():
            assert np.isfinite(arr).all() and len(arr)==120
            for r,v in zip(rows,arr):
                r[k] = float(v)
        write(OUT/(name+'.csv'), rows)
        result = dict(clip=name, protocol='ground-plane' if extra else 'cross-view',
                      adjusted_x100=100*np.mean([float(r['adjusted_cps']) for r in rows]),
                      **{k:float(v.mean()) for k,v in cols.items()})
        print(result, flush=True)
        summaries.append(result)
        for path in files+[controls]:
            hashes[path.relative_to(cps.ROOT).as_posix()] = sha(path)
    write(OUT/'summary.csv', summaries)
    (OUT/'hashes.json').write_text(json.dumps(hashes, indent=2))
    assert cv.imwrite(str(OUT/'arc-check.jpg'), np.vstack(strips))
    assert cv.imwrite(str(DOC/'arc-views.jpg'), np.vstack([strips[i] for i in [1,4]]))


def write(path, rows):
    with path.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    evaluate()

