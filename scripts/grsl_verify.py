"""Offline integrity and aggregation checks. Uses only the standard library."""
import csv
import hashlib
import json
import math
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/'regional-landmarks/grsl'


def read(name):
    with (DATA/(name+'.csv')).open() as f:
        return list(csv.DictReader(f))


def average(rows, key):
    return mean(float(r[key]) for r in rows)


def verify():
    paths = json.loads((DATA/'hashes.json').read_text())
    for key, digest in paths.items():
        assert hashlib.sha256((ROOT/key).read_bytes()).hexdigest() == digest, key
    times = read('time-control')
    summary = read('summary')
    assert len(times)==720 and len(summary)==6
    assert len({r['clip'] for r in summary})==6
    for result in summary:
        name = result['clip']
        rows = read(name)
        reverse = [r for r in times if r['clip']==name]
        for part in [rows,reverse]:
            assert [int(r['frame']) for r in part] == list(range(120))
        for r,t in zip(rows,reverse):
            raw, base = float(r['cps']), float(r['shifted_control'])
            assert math.isclose((raw-base)/max(1-base,1e-6),float(t['aligned']),abs_tol=1e-7)
            assert math.isclose(float(t['aligned']),float(r['adjusted_cps']),abs_tol=1e-7)
        for k in ['proxy','generated','later','reverse','real_pair','real_reverse']:
            if result[k]:
                assert math.isclose(float(result[k]), average(rows,k), abs_tol=1e-7)
        assert math.isclose(float(result['adjusted_x100']),100*average(rows,'adjusted_cps'))
        print(name, 'CPS x100 and reversed', *(round(100*average(reverse,k),2) for k in ['aligned','reversed']),
              'LPIPS', round(average(rows,'generated'),4))
    for name,count in [('real-control',5),('shift-control',30)]:
        rows=read(name)
        assert len(rows)==5*count
        for i in range(0,len(rows),5):
            block=rows[i:i+5]
            assert [int(r.get('dx',r.get('shift'))) for r in block]==[0,4,8,16,32]
            if name=='shift-control':
                for key in ('adjusted','raw'):
                    seq=[float(r[key]) for r in block]
                    assert seq==sorted(seq,reverse=True)
        for k in ['raw','adjusted']+(['lpips'] if name=='real-control' else []):
            seq=[average(rows[i::5],k) for i in range(5)]
            assert seq==sorted(seq,reverse=k!='lpips')
            print(name,k,[round(x,4) for x in seq])


if __name__=='__main__':
    verify()

