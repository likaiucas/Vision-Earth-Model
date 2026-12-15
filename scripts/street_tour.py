"""Generate a modeled street-level tour and frame-aligned bounding box annotations."""

import argparse
from bisect import bisect_right
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from xml.etree import ElementTree as ET

from aerial_render import verify_video


def camera_track(spec, frames):
    keys = spec.get("camera_keyframes")
    if not keys:
        pose = (*spec["follow_camera_m"], spec["look_ahead_m"], spec["look_height_m"],
                spec.get("landmark_bias", .25))
        return [pose] * frames
    times = [key["progress"] for key in keys]
    if times[0] != 0 or times[-1] != 1 or any(a >= b for a, b in zip(times, times[1:])):
        raise ValueError("Camera keyframes must progress strictly from 0 to 1")
    poses = [(*key["follow_camera_m"], key["look_ahead_m"], key["look_height_m"], key["landmark_bias"])
             for key in keys]
    track = []
    for index in range(frames):
        progress = index / max(1, frames - 1)
        segment = min(bisect_right(times, progress) - 1, len(keys) - 2)
        t = (progress - times[segment]) / (times[segment + 1] - times[segment])
        weight = t * t * (3 - 2 * t)
        track.append(tuple(a + (b - a) * weight for a, b in zip(poses[segment], poses[segment + 1])))
    return track


def route_positions(root, nodes, spec, fps, frames):
    way = root.find(f"way[@id='{spec['way_id']}']")
    if way is None:
        raise ValueError("Route way is missing from the OSM extract")
    tags = {tag.get("k"): tag.get("v") for tag in way.findall("tag")}
    if (tags.get("location") == "underground" or float(tags.get("layer", "0")) < 0
            or tags.get("tunnel", "no") != "no"):
        raise ValueError("Street tour route must be above ground")
    route = [nodes[n.get("ref")] for n in way.findall("nd")]
    if spec.get("reverse"):
        route.reverse()
    origin = route[0]
    scale = (111320, 111320 * math.cos(math.radians(origin[0])))

    def local(point):
        return tuple((p - o) * s for p, o, s in zip(point, origin, scale))

    def geo(north_east):
        return tuple(o + p / s for o, p, s in zip(origin, north_east, scale))

    route = list(map(local, route))
    route = [point for i, point in enumerate(route) if i == 0 or point != route[i - 1]]
    cumulative = [0]
    for a, b in zip(route, route[1:]):
        cumulative.append(cumulative[-1] + math.dist(a, b))
    start, speed = spec["start_m"], spec["speed_mps"]
    end_speed = spec.get("end_speed_mps", speed)
    duration = (frames - 1) / fps
    if (start < 0 or speed <= 0 or end_speed < 0
            or start + (speed + end_speed) * duration / 2 > cumulative[-1]):
        raise ValueError(f"Trip exceeds mapped way of length {cumulative[-1]:.1f} m")
    has_camera = "follow_camera_m" in spec or "camera_keyframes" in spec
    if has_camera:
        focus = local(spec["landmark"])
        track = camera_track(spec, frames)
    for i in range(frames):
        time = i / fps
        progress = time / duration if duration else 0
        distance = time * (speed + (end_speed - speed) * progress / 2)
        offset = start + distance
        j = min(bisect_right(cumulative, offset) - 1, len(route) - 2)
        a, b = route[j:j + 2]
        length = cumulative[j + 1] - cumulative[j]
        heading = tuple((y - x) / length for x, y in zip(a, b))
        forward_n, forward_e = heading
        point = [x + (offset - cumulative[j]) * d for x, d in zip(a, heading)]
        point[0] -= spec.get("right_offset_m", 0) * forward_e
        point[1] += spec.get("right_offset_m", 0) * forward_n
        pose = (*geo(point), spec.get("actor_ground_m", .025), math.atan2(forward_e, forward_n), distance)
        if not has_camera:
            yield pose
            continue
        boom, altitude, side, look_ahead, look_height, guide = track[i]
        eye = (point[0] - boom * forward_n - side * forward_e,
               point[1] - boom * forward_e + side * forward_n)
        direction = tuple(f - p for f, p in zip(focus, point))
        norm = math.hypot(*direction)
        direction = tuple((1 - guide) * h + guide * d / max(norm, 1)
                          for h, d in zip(heading, direction))
        look = tuple(p + look_ahead * d for p, d in zip(point, direction))
        yield (*geo(eye), altitude, *geo(look), look_height, *pose)


def xyz(values):
    return list(map(float, values.split(",")))


def cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def unit(v):
    length = math.hypot(*v)
    return [value / length for value in v]


def corners(box):
    return [[box[3 + j if i & (1 << j) else j] for j in range(3)] for i in range(8)]


def screen_box(points, eye, target, up, width, height, focal):
    forward = unit([a - b for a, b in zip(target, eye)])
    # JOGL converts the world to OpenGL by negating Z, which reverses the cross product.
    right = cross(up, forward)
    camera_points = []
    for point in points:
        relative = [a - b for a, b in zip(point, eye)]
        camera_points.append([sum(a * b for a, b in zip(relative, axis))
                              for axis in (right, up, forward)])
    near = .25
    visible = [p for p in camera_points if p[2] >= near]
    for i, a in enumerate(camera_points):
        for bit in (1, 2, 4):
            j = i ^ bit
            if i >= j:
                continue
            b = camera_points[j]
            if min(a[2], b[2]) < near < max(a[2], b[2]):
                s = (near - a[2]) / (b[2] - a[2])
                visible.append([a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s, near])
    if not visible:
        return None
    x = [width / 2 + focal * p[0] / p[2] for p in visible]
    y = [height / 2 - focal * p[1] / p[2] for p in visible]
    box = [max(0, min(x)), max(0, min(y)), min(width, max(x)), min(height, max(y))]
    return [round(v, 2) for v in box] if box[2] > box[0] and box[3] > box[1] else None


def annotations(directory, dimensions, fps, spec):
    width, height = dimensions
    focal = height / (2 * math.tan(math.radians(26)))
    static_rows = (directory / "static-boxes.txt").read_text().splitlines()
    static = {}
    for row in static_rows[1:]:
        id_, label, bounds = row.split("|")
        static[id_ + "/" + label] = {"class": label, "bbox_world_xyzxyz_m": xyz(bounds)}
    data = {"mode": spec["mode"], "resolution": dimensions, "fps": fps,
            "coordinates": "WGS84 tangent plane in metres, +X east, +Y up, +Z north",
            "projection_origin_lat_lon": xyz(static_rows[0]), "route": spec,
            "camera_intrinsics": {"fx": focal, "fy": focal, "cx": width / 2, "cy": height / 2, "near_m": .25, "far_m": 1500},
            "bbox_2d": "clipped projected bounding boxes, xyxy pixels; occlusion not tested",
            "static_objects": static, "frames": [], "trajectories": {}}
    static_points = {id_: corners(meta["bbox_world_xyzxyz_m"]) for id_, meta in static.items()}
    frame = None
    for row in (directory / "frame-boxes.txt").read_text().splitlines():
        fields = row.split("|")
        if fields[0] == "camera":
            eye, target, up = map(xyz, fields[1:])
            index = len(data["frames"])
            frame = {"frame_index": index, "time_s": index / fps,
                     "camera": {"eye_xyz_m": eye, "look_at_xyz_m": target, "up_xyz": up},
                     "actors": {}, "static_bbox_2d_xyxy_px": {}}
            for id_, points in static_points.items():
                bbox = screen_box(points, eye, target, up, width, height, focal)
                if bbox is not None:
                    frame["static_bbox_2d_xyxy_px"][id_] = bbox
            data["frames"].append(frame)
            continue
        id_, label, anchor, yaw, local, bounds = fields
        anchor, yaw = xyz(anchor), float(yaw)
        c, s = math.cos(yaw), math.sin(yaw)
        oriented = [(anchor[0] + c*x + s*z, anchor[1] + y, anchor[2] - s*x + c*z)
                    for x, y, z in corners(xyz(local))]
        frame["actors"][id_] = {"class": label, "position_xyz_m": anchor, "yaw_rad": yaw,
                                 "bbox_local_xyzxyz_m": xyz(local), "bbox_world_xyzxyz_m": xyz(bounds),
                                 "bbox_2d_xyxy_px": screen_box(oriented, eye, target, up, width, height, focal)}
        data["trajectories"].setdefault(id_, []).append(
            {"time_s": frame["time_s"], "position_xyz_m": anchor, "yaw_rad": yaw})
    return data


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("osm", type=Path)
    cli.add_argument("route", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--classpath", required=True)
    cli.add_argument("--java", default=os.environ.get("O2W_JAVA", "java"))
    cli.add_argument("--ffmpeg", default=os.environ.get("O2W_FFMPEG", "ffmpeg"))
    cli.add_argument("--fps", type=int, default=12)
    cli.add_argument("--seconds", type=int, default=5)
    args = cli.parse_args()
    spec = json.loads(args.route.read_text(encoding="utf-8"))
    if spec["mode"] not in {"walk", "cycle", "drive"} or args.fps <= 0 or args.seconds <= 0:
        cli.error("Invalid mode or video timing")
    size = 640, 360
    count = args.fps * args.seconds
    root = ET.parse(args.osm).getroot()
    nodes = {n.get("id"): (float(n.get("lat")), float(n.get("lon"))) for n in root.findall("node")}
    rows = route_positions(root, nodes, spec, args.fps, count)
    extras = spec.get("traffic", [])
    main_models = {"walk": ("walker-01",), "drive": ("vehicle-01",), "cycle": ("rider-01", "bicycle-01")}
    ids = set(main_models[spec["mode"]])
    for actor in extras:
        id_, mode = actor["id"], actor["mode"]
        if (not re.fullmatch(r"[a-z0-9][a-z0-9-]*", id_) or mode not in (*main_models, "train")
                or not re.fullmatch(r"[0-9a-fA-F]{6}", actor["color"])):
            cli.error(f"Invalid traffic ID, activity, or color for {id_}")
        model_ids = {id_, f"{id_}-bike"} if mode == "cycle" else {id_}
        if model_ids & (ids | {"atomium-01"}):
            cli.error(f"Traffic ID conflicts with another model: {id_}")
        ids.update(model_ids)
    routes = [route_positions(root, nodes, actor, args.fps, count) for actor in extras]
    payload = []
    for camera_row, *poses in zip(rows, *routes, strict=True):
        fields = [*camera_row, len(extras)]
        for actor, pose in zip(extras, poses):
            fields.extend((actor["id"], actor["mode"], actor["color"], *pose))
        payload.append(" ".join(map(str, fields)))
    args.output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="o2w-street-") as staging:
        stage = Path(staging)
        source = Path(__file__).with_name("StreetTour.java")
        platform = spec.get("platform")
        platform_args = [*map(str, platform["edge_way_ids"]), str(platform["height_m"])] if platform else []
        with (args.output / "render.log").open("wb") as log:
            subprocess.run([args.java, "--enable-native-access=ALL-UNNAMED", "-cp", args.classpath,
                            str(source), str(args.osm.resolve()), staging, spec["mode"],
                            *map(str, size), *map(str, spec["landmark"]), *platform_args],
                           input="\n".join(payload).encode(),
                           stdout=log, stderr=subprocess.STDOUT, check=True)
        labels = annotations(stage, size, args.fps, spec)
        if (len(labels["frames"]) != count or len(list(stage.glob("*.png"))) != count
                or set(labels["trajectories"]) != ids
                or any(len(path) != count for path in labels["trajectories"].values())):
            raise RuntimeError("Rendered frame and annotation counts differ")
        main_ids = main_models[spec["mode"]]
        if any(frame["actors"][id_]["bbox_2d_xyxy_px"] is None for frame in labels["frames"] for id_ in main_ids):
            raise RuntimeError("The tour subject left the camera frame")
        (args.output / "annotations.json").write_text(json.dumps(labels, separators=(",", ":")), encoding="utf-8")
        for obj in stage.glob("*.obj"):
            shutil.copyfile(obj, args.output / obj.name)
        shutil.copyfile(stage / "static-scene.zip", args.output / "static-scene.zip")
        output = args.output / "street-tour.mp4"
        subprocess.run([args.ffmpeg, "-v", "error", "-framerate", str(args.fps),
                        "-i", str(stage / "%04d.png"), "-c:v", "libx264", "-crf", "20",
                        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output)], check=True)
        verify_video(args.ffmpeg, output, count)
    print(f"{args.output}: {count} frames, {len(labels['static_objects'])} static objects", flush=True)


if __name__ == "__main__":
    main()
