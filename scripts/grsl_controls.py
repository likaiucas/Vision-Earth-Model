"""Controls for trajectory sensitivity and known spatial translations."""
import csv

import cv2 as cv
import numpy as np

import aerial_contours as c
from grsl_ortho import OUT


def score(src, dst):
    scores = [c.match(c.edges(src, s), c.edges(dst, s), s)[:2] for s, _ in c.SCALES]
    raw, base = np.average(scores, axis=0, weights=[w for _, w in c.SCALES])
    return raw, (raw-base)/max(1-base, 1e-6)


def read(path):
    v = cv.VideoCapture(str(path))
    result = []
    for _ in range(120):
        ok, frame = v.read()
        if not ok:
            raise ValueError(path)
        result.append(cv.resize(frame, (640, 360), interpolation=cv.INTER_AREA))
    v.release()
    return result


def run():
    cv.setNumThreads(2)
    shifts = []
    with (OUT/'time-control.csv').open('w', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['clip','frame','aligned','reversed'])
        for name, p in c.CASES.items():
            proxy = read(p/'reference.mp4')
            generated = read(p/('eiffel-orbit-realistic.mp4' if name=='eiffel-old' else 'realistic.mp4'))
            with (c.OUT/(name+'.csv')).open() as src:
                aligned = [float(row['adjusted_cps']) for row in csv.DictReader(src)]
            reverse = []
            for i, frame in enumerate(proxy):
                r = score(frame, generated[119-i])[1]
                reverse.append(r)
                writer.writerow([name,i,aligned[i],r])
                if i in [12,36,60,84,108]:
                    assert abs(score(frame, generated[i])[1]-aligned[i]) < 0.0001
                    for dx in (0,4,8,16,32):
                        shifts.append([name,i,dx,*score(frame,np.roll(frame, dx, axis=1))])
            print(name, np.mean(aligned), np.mean(reverse), flush=True)
            handle.flush()
    with (OUT/'shift-control.csv').open('w', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['clip','frame','shift','raw','adjusted'])
        writer.writerows(shifts)
    data = np.asarray([r[3:] for r in shifts]).reshape(30,5,2)
    print(data.mean(axis=0), np.all(np.diff(data, axis=1)<=0))


if __name__ == '__main__':
    run()

