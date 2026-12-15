"""Sensitivity to ground-plane offsets between two real IGN mosaics."""
import json

import cv2 as cv
import lpips
import numpy as np
import torch

from grsl_controls import score
from grsl_eval import image, ortho, resize, tensor, write, OUT, YEARS
from vem_pairs import load_pairs


@torch.inference_mode()
def main():
    cv.setNumThreads(2)
    torch.set_num_threads(4)
    model = lpips.LPIPS(net='squeeze', version='0.1').eval()
    proxy=load_pairs()['arc']['proxy']
    camera=json.loads(proxy.with_name('capture.json').read_text())
    mosaics=[image(OUT/(year+'.jpg')) for year in YEARS]
    rows = []
    for i in (12,36,60,84,108):
        a,b = (ortho(m, camera, i) for m in mosaics)
        for dx in (0,4,8,16,32):
            target = np.roll(b, dx, axis=1)
            raw, adjusted = score(a, target)
            d = model(tensor([resize(a)]), tensor([resize(target)])).item()
            rows.append(dict(frame=i, dx=dx, raw=raw, adjusted=adjusted, lpips=d))
    write(OUT/'real-control.csv', rows)
    print(np.mean(np.array([list(r.values()) for r in rows]).reshape(5,5,5),axis=0))


if __name__ == '__main__':
    main()

