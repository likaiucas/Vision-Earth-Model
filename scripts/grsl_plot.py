"""Draw a vector figure from the per-frame scores. Time bins are disjoint."""
import csv
from pathlib import Path

import numpy as np
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/'regional-landmarks/grsl/paired'


def plot():
    c = Canvas(str(ROOT/'doc/vem-letter/arc-traces.pdf'), pagesize=(248,176), invariant=True)
    c.setTitle("Arc de Triomphe | Time profiles")
    c.setFillColor(HexColor('#102e43'))
    c.rect(0,160,248,16,fill=1,stroke=0)
    c.setFont('Helvetica-Bold',9)
    c.setFillColorRGB(1,1,1)
    c.drawCentredString(124,165,'Paris  /  Arc de Triomphe     ·     Nadir pass')
    appearance=list(csv.DictReader((DATA/'appearance.csv').open()))
    series=[]
    for role in ('without','with'):
        rows=list(csv.DictReader((DATA/f'arc-{role}.csv').open()))
        for row,values in zip(rows,appearance,strict=True):
            assert row['frame']==values['frame']
            row['generated']=values[role]
        series.append(rows)
    for k, baseline, low, high, ticks, label, scale in [
            ('generated', 92, .2, .4, [.2,.25,.3,.35,.4], 'LPIPS', 1),
            ('adjusted_cps', 18, 0, 40, [0,10,20,30,40], 'Adjusted CPS x 100', 100)]:
        def y(v):
            return baseline + 49*(v-low)/(high-low)
        c.setFont('Helvetica-Bold',8)
        c.setFillColorRGB(0,0,0)
        c.drawString(24,baseline+54,label)
        c.setFont('Helvetica',7)
        for t in ticks:
            c.setLineWidth(.6 if t==0 else .3)
            c.setStrokeColor(HexColor('#778088' if t==0 else '#b4bcc1'))
            c.line(24,y(t),238,y(t))
            c.drawRightString(20,y(t)-2,str(t))
        for i in range(6):
            x=24+214*i/5
            c.line(x,baseline,x,baseline+49)
            if baseline == 18:
                c.drawCentredString(x,baseline-10,str(i) if i<5 else '5 s')
        for j,rows in enumerate(series):
            values=np.array([float(r[k]) for r in rows]).reshape(20,6).mean(axis=1)*scale
            assert min(values)>=low and max(values)<=high
            c.setStrokeColor(HexColor(['#004b87','#b64510'][j]))
            c.setLineWidth(1.45)
            if j:
                c.setDash(3,1.6)
            pts = [(24+214*(i+.5)/len(values),y(v)) for i,v in enumerate(values)]
            c.lines([(*a,*b) for a,b in zip(pts,pts[1:])])
            if k=='generated':
                x = 79+85*j
                c.line(x,149,x+17,149)
                c.drawString(x+20,147,'With photo' if j else 'Without photo')
            c.setDash()
    c.save()


if __name__=='__main__':
    plot()

