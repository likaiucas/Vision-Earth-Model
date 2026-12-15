"""Evaluate archived H3 clips with multiscale oriented edge distance. Requires numpy, opencv and ffmpeg."""
import argparse
import csv
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2 as cv
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'regional-landmarks/aerial-regression/verified'
NEW = ROOT / 'regional-landmarks/h3-reference-rerun'
OUT = NEW / 'auto-contours'
CASES = {
    'arc-old': BASE / 'arc-de-triomphe-nadir-v2/minimax-h3',
    'arc-new': NEW / 'arc-de-triomphe-dec06-final',
    'sydney-old': BASE / 'sydney-harbour-traverse/minimax-h3',
    'sydney-new': NEW / 'sydney-harbour-dec06',
    'eiffel-old': ROOT / 'eiffel-api-result',
    'eiffel-new': NEW / 'eiffel',
}
SCALES = [(4, .40), (2, .35), (1, .25)]
SHIFTS = [(80, 0), (-80, 0), (0, 48), (0, -48)]


def edges(frame, scale):
    gray = cv.cvtColor(frame, cv.COLOR_BGR2GRAY)
    if scale != 1:
        gray = cv.resize(gray, (640 // scale, 360 // scale), interpolation=cv.INTER_AREA)
    blur = cv.GaussianBlur(gray, (5, 5), 1.0)
    dx = cv.Sobel(blur, cv.CV_16S, 1, 0)
    dy = cv.Sobel(blur, cv.CV_16S, 0, 1)
    mask = cv.Canny(dx, dy, 30, 75, L2gradient=True)
    mask[[0, -1], :] = 0
    mask[:, [0, -1]] = 0
    y, x = np.nonzero(mask)
    angles = cv.phase(dx[y, x].astype('f'), dy[y, x].astype('f'), angleInDegrees=True)
    return mask, y, x, angles.ravel() % 180 if angles is not None else np.empty(0)


def match(source, target, scale):
    mask, y, x, theta = source
    other, ty, tx, phi = target
    if not len(y):
        raise ValueError("No proxy edges")
    distances = np.full((len(y), 5), np.inf, dtype='f')
    bins = np.rint(theta / 15).astype(int) % 12
    for index in range(12):
        selected = np.abs((phi - index * 15 + 90) % 180 - 90) <= 22.5
        if not np.any(selected):
            continue
        plane = np.ones_like(other)
        plane[ty[selected], tx[selected]] = 0
        field = cv.distanceTransform(plane, cv.DIST_L2, cv.DIST_MASK_PRECISE)
        points = bins == index
        px, py = x[points], y[points]
        distances[points, 0] = field[py, px]
        for col, (sx, sy) in enumerate(SHIFTS, 1):
            distances[points, col] = field[(py + sy // scale) % mask.shape[0],
                                           (px + sx // scale) % mask.shape[1]]
    scores = np.exp(-.5 * (distances * scale / 5) ** 2)
    return float(scores[:, 0].mean()), float(scores[:, 1:].mean()), distances[:, 0]


def panel(a, b, source, target, distances):
    mask, y, x, _ = source
    other = target[0]
    overlay = (b * .27).astype('uint8')
    overlay[other > 0] = (255, 145, 55)
    overlay[y, x] = np.where((distances <= 5)[:, None], (80, 255, 100), (65, 65, 255))
    heat = np.zeros_like(a)
    heat[y, x] = cv.applyColorMap(np.minimum(distances * 255 / 15, 255).astype('uint8'),
                                  cv.COLORMAP_TURBO).reshape(-1, 3)
    heat = cv.dilate(heat, np.ones((2, 2), dtype='uint8'))
    return np.vstack((np.hstack((a, b, overlay)),
                      np.hstack((cv.cvtColor(mask, cv.COLOR_GRAY2BGR),
                                 cv.cvtColor(other, cv.COLOR_GRAY2BGR), heat))))


def run(name, ffmpeg):
    folder = CASES[name]
    rendered = 'eiffel-orbit-realistic.mp4' if name == 'eiffel-old' else 'realistic.mp4'
    clips = [cv.VideoCapture(str(folder / path)) for path in ('reference.mp4', rendered)]
    if any(not v.isOpened() or abs(v.get(cv.CAP_PROP_FPS)-24) > .001 for v in clips):
        raise ValueError(name + ': expected 24 fps input')
    rows = []
    tmp = OUT / (name + '.part.mp4')
    command = [ffmpeg, '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'bgr24',
               '-s', '1920x720', '-r', '24', '-i', '-', '-c:v', 'libx264', '-threads', '3',
               '-preset', 'veryfast', '-crf', '18', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(tmp)]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        for i in range(120):
            frames = [v.read()[1] for v in clips]
            if any(frame is None for frame in frames):
                raise ValueError(f'{name} missing frame {i}')
            a, b = [cv.resize(frame, (640, 360), interpolation=cv.INTER_AREA) for frame in frames]
            raw = null = 0
            for scale, weight in SCALES:
                source, target = edges(a, scale), edges(b, scale)
                score, chance, distances = match(source, target, scale)
                raw += weight * score
                null += weight * chance
                if i == 60:
                    assert match(source, source, scale)[0] > .9999
            rows.append([i, i / 24, raw, null, (raw-null) / max(1-null, 1e-6)])
            encoder.stdin.write(panel(a, b, source, target, distances).tobytes())
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError(name + ' encoding failed')
    for clip in clips:
        clip.release()
    tmp.replace(OUT / (name + '.mp4'))
    with (OUT / (name + '.csv')).open('w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['frame', 'seconds', 'cps', 'shifted_control', 'adjusted_cps'])
        writer.writerows(rows)
    print(name, np.mean(rows, axis=0)[2:], flush=True)
    return name, [[round(value, 6) for value in row[2:]] for row in rows]


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--ffmpeg', default='ffmpeg')
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    cv.setNumThreads(1)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = dict(pool.map(lambda name: run(name, args.ffmpeg), CASES))
    (OUT / 'scores.js').write_text('window.autoScores = ' + json.dumps(results) + ';', encoding='utf-8')
