"""Replay the Arc flight with one edited endpoint, using the standard aerial renderer."""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess

from aerial_render import sample_poses, sha256

ARC_MAP = 'bf367893a37c2c4d7307484cc1e6f601cebffaae3c7c453e664879055d558e71'


def midpoint(program):
    return list(sample_poses(program['poses'], fps=24, count=120))[60]


def flight_pair(program):
    if len(program['poses']) != 2 or program['fov_y'] != 43:
        raise ValueError('Use the Arc nadir flight with two waypoints and a 43 degree lens')
    if [(p['time_seconds'], p['position_lat_lon_m'][2]) for p in program['poses']] != [(0,395),(5,395)]:
        raise ValueError('Expected a level 395 m pass lasting five seconds')
    program = deepcopy(program)
    level = midpoint(program)
    # The only change to the program. The target and the horizontal track stay fixed.
    end_position = program['poses'][-1]['position_lat_lon_m']
    end_position[2] = 195
    descending = midpoint(program)
    return level, descending


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('osm', type=Path)
    p.add_argument('trajectory', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--classpath', required=True)
    p.add_argument('--java', default=os.environ.get('O2W_JAVA', 'java'))
    args = p.parse_args()
    program = json.loads(args.trajectory.read_text(encoding='utf-8-sig'))
    poses = flight_pair(program)
    args.output.mkdir(parents=True, exist_ok=False)
    inputs = '\n'.join(' '.join(map(str, pose['position_lat_lon_m'] + pose['look_at_lat_lon_m']))
                       for pose in poses) + '\n'
    for mode in ('rgb', 'semantic'):
        out = args.output / mode
        out.mkdir()
        cmd = [args.java, '--enable-native-access=ALL-UNNAMED', '-cp', args.classpath,
               str(Path(__file__).with_name('AerialFrames.java')), str(args.osm.resolve()),
               str(out.resolve()), '640', '360', str(program['fov_y']), '5', '6000', mode]
        with (out/'render.log').open('wb') as log:
            subprocess.run(cmd, input=inputs.encode('ascii'), stdout=log, stderr=subprocess.STDOUT, check=True)
    report = measure(args.output)
    record = dict(osm_sha256=sha256(args.osm), trajectory_sha256=sha256(args.trajectory),
                  poses=poses, fov_y=program['fov_y'], measurements=report)
    (args.output/'pair.json').write_text(json.dumps(record, indent=2)+'\n', encoding='utf8')
    if record['osm_sha256'] != ARC_MAP:
        print('Map differs from the archived extract. Counts may differ.')
    print(report)


def measure(root):
    """Count the central building component on each lossless semantic pass."""
    import cv2 as cv
    import numpy as np
    depth = np.fromfile(root/'rgb/depth.raw', dtype='<u2').reshape(2,360,640)
    rows = []
    for n in range(2):
        im = cv.imread(str(root/'semantic'/f'{n:06d}.png'))
        mask = np.all(im == (77,97,224), axis=2).astype('uint8')
        _, labels, stats, _ = cv.connectedComponentsWithStats(mask, connectivity=8)
        component = labels[180,320]
        if not component:
            raise ValueError('No building at the principal point')
        values = depth[n][labels == component]
        if np.any(values == 65535):
            raise ValueError('Missing depth on the central building')
        rows.append(dict(area_px=int(stats[component,cv.CC_STAT_AREA]),
                         median_depth_m=float(np.median(values))/10))
    return rows


if __name__ == '__main__':
    main()
