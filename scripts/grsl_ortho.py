"""Fetch two IGN orthophoto mosaics over the Arc path, independent of the H3 input."""
import hashlib
import io
import json
from http.client import HTTPException
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlencode

from PIL import Image

OUT = Path(__file__).resolve().parents[1] / 'regional-landmarks/grsl'
BOUNDS = [254863.234372504, 6253035.008594912, 256104.36031770095, 6253908.141939085]
YEARS = ('2011-2015', '2016-2020')
EIFFEL = [254367, 6250270, 256367, 6251395]


def fetch(period, *, tower=False):
    bounds = EIFFEL if tower else BOUNDS
    size = (1280, 720) if tower else (1860, 1308)
    url = 'https://data.geopf.fr/wms-r?' + urlencode(dict(
        SERVICE='WMS', VERSION='1.3.0', REQUEST='GetMap',
        LAYERS='ORTHOIMAGERY.ORTHOPHOTOS' + period, STYLES='', CRS='EPSG:3857',
        BBOX=','.join(map(str, bounds)), WIDTH=size[0], HEIGHT=size[1], FORMAT='image/jpeg'))
    target = OUT / (('tower-' if tower else '') + period + '.jpg')
    if target.exists():
        meta = json.loads(target.with_suffix('.json').read_text())
        if meta['url'] != url or hashlib.sha256(target.read_bytes()).hexdigest() != meta['sha256']:
            raise ValueError('Cached image does not match request or recorded digest')
        return
    for attempt in range(3):
        try:
            with urlopen(url, timeout=45) as response:
                b = response.read()
            im = Image.open(io.BytesIO(b))
            im.load()
            if im.size != size or im.convert('L').getextrema()[1] - im.convert('L').getextrema()[0] < 40:
                raise ValueError('Missing imagery')
            target.write_bytes(b)
            meta = dict(url=url, source='IGN France, Geoplateforme', bounds_epsg3857=bounds,
                        layer_period=period, sha256=hashlib.sha256(b).hexdigest())
            target.with_suffix('.json').write_text(json.dumps(meta, indent=2))
            print(period, meta, flush=True)
            return
        except (OSError, ValueError, HTTPException) as exc:
            print(exc, flush=True)
            if attempt == 2:
                raise


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    for year in YEARS:
        fetch(year)
    fetch(YEARS[0], tower=True)

