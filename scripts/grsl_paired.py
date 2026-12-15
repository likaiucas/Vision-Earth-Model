"""Recompute the paired release tables from the approved videos, without API calls."""
import csv
import json
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import cv2 as cv
from vem_pairs import load_pairs,ROOT,proxy_role
from grsl_controls import read,score

OUT=ROOT/'regional-landmarks/grsl/paired'


def write(name,rows):
    with (OUT/name).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def measure(item):
    key,paths=item
    proxy=read(paths['proxy'])
    results=[]
    offsets=[]
    for n in [12,36,60,84,108]:
        for dx in [0,4,8,16,32]:
            raw,adj=score(proxy[n],np.roll(proxy[n],dx,axis=1))
            offsets.append(dict(site=key,frame=n,dx=dx,raw=raw,adjusted=adj))
    for role in ('without','with'):
        reference=paths[proxy_role(paths,role)]
        submitted=proxy if reference==paths['proxy'] else read(reference)
        video=read(paths[role])
        rows=[]
        for n,a in enumerate(submitted):
            raw,adjusted=score(a,video[n])
            reverse=score(a,video[119-n])[1]
            control=(raw-adjusted)/(1-adjusted)
            rows.append(dict(frame=n,raw=raw,control=control,adjusted_cps=adjusted,reverse=reverse))
        write(f'{key}-{role}.csv',rows)
        row=dict(site=key,condition=role,**{k:np.mean([r[k] for r in rows]) for k in list(rows[0])[1:]})
        results.append(row)
        print(row,flush=True)
    return results,offsets


def appearance(paths):
    import torch
    import lpips
    from grsl_eval import read_stream, resize, ortho, tensor, image, YEARS
    torch.set_num_threads(4)
    model=lpips.LPIPS(net='squeeze',version='0.1').eval()
    cap=json.loads(paths['proxy'].with_name('capture.json').read_text())
    def dist(a,b):
        with torch.inference_mode():
            return np.concatenate([model(tensor(a[i:i+8]),tensor(b[i:i+8])).flatten().numpy() for i in range(0,len(a),8)])
    early,late=[[resize(ortho(im,cap,i)) for i in range(120)] for im in [image(OUT.parent/(y+'.jpg')) for y in YEARS]]
    cols={}
    for role in ('proxy','without','with'):
        stream=read_stream(paths[role])
        cols[role]=dist(stream,early)
        cols[role+'_reverse']=dist(stream,early[::-1])
        cols[role+'_later']=dist(stream,late)
    cols['mosaics']=dist(late,early)
    cols['mosaics_reverse']=dist(late,early[::-1])
    write('appearance.csv',[dict(frame=n,**{k:v[n] for k,v in cols.items()}) for n in range(120)])
    print({k:float(v.mean()) for k,v in cols.items()},flush=True)


if __name__=='__main__':
    cv.setNumThreads(1)
    pairs=load_pairs()
    OUT.mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs=[pool.submit(measure,item) for item in pairs.items()]
        appearance(pairs['arc'])
        rows=[job.result() for job in jobs]
    write('summary.csv',[r for rs,_ in rows for r in rs])
    write('offsets.csv',[o for _,os in rows for o in os])
