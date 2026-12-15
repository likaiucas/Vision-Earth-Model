"""Render synchronized OSM2World RGB, metric depth and camera metadata."""

import argparse
from bisect import bisect_right
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile

from aerial_osm import DEFAULT_OVERPASS, camera_bounds, covers, download_osm, osm_bounds


def sample_poses(poses, fps, count):
    times = [pose["time_seconds"] for pose in poses]
    if not times or times[0] != 0 or any(b <= a for a, b in zip(times, times[1:])):
        raise ValueError("Camera samples must start at zero and increase in time")
    for index in range(count):
        time = index / fps
        left = bisect_right(times, time) - 1
        right = min(left + 1, len(times) - 1)
        fraction = 0 if left == right else (time - times[left]) / (times[right] - times[left])
        values = {}
        for key in ("position_lat_lon_m", "look_at_lat_lon_m"):
            a, b = poses[left][key], poses[right][key]
            if len(a) != 3 or len(b) != 3:
                raise ValueError(f"Expected latitude, longitude and elevation for {key}")
            values[key] = [u + (v - u) * fraction for u, v in zip(a, b)]
        yield {"frame_index": index, "time_seconds": time, **values}


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_video(ffmpeg, path, expected_frames):
    result = subprocess.run([ffmpeg, "-v", "error", "-xerror", "-progress", "pipe:1",
                             "-i", str(path), "-map", "0:v:0", "-f", "null", "-"],
                            capture_output=True, text=True, check=True)
    counts = re.findall(r"^frame=\s*(\d+)", result.stdout, re.MULTILINE)
    if not counts or int(counts[-1]) != expected_frames:
        raise RuntimeError(f"Unexpected decoded frame count for {path}")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("osm", type=Path)
    cli.add_argument("trajectory", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--classpath", help="OSM2World desktop runtime classpath")
    cli.add_argument("--java", default=os.environ.get("O2W_JAVA", "java"))
    cli.add_argument("--ffmpeg", default=os.environ.get("O2W_FFMPEG", "ffmpeg"))
    cli.add_argument("--fps", type=int, default=24)
    cli.add_argument("--seconds", type=int, default=5)
    cli.add_argument("--resolution", nargs=2, type=int, default=(640, 360))
    cli.add_argument("--download-osm", action="store_true", help="download coverage if the OSM file is absent")
    cli.add_argument("--overpass-url", default=DEFAULT_OVERPASS)
    cli.add_argument("--coverage-padding-m", type=float, default=130)
    cli.add_argument("--ground-elevation-m", type=float, default=0)
    cli.add_argument("--ground-gap-fill-m", type=float,
                     help="optional modeled ground plane below mapped surfaces, clipped to the extract bounds")
    cli.add_argument("--include-osm-bounds", type=Path,
                     help="keep the extent of an existing XML extract when computing download bounds")
    cli.add_argument("--bounds-only", action="store_true", help="print the required download bounds without rendering")
    args = cli.parse_args()
    width, height = args.resolution
    if min(width, height) < 2 or width % 2 or height % 2 or args.fps <= 0 or args.seconds <= 0:
        cli.error("Use even dimensions and positive fps and duration")
    spec = json.loads(args.trajectory.read_text(encoding="utf-8-sig"))
    count = args.fps * args.seconds
    frames = list(sample_poses(spec["poses"], args.fps, count))
    fovy = spec["fov_y"]
    near, far = 5, 6000
    if (not 0 < fovy < 180 or not math.isfinite(args.ground_elevation_m)
            or not math.isfinite(args.coverage_padding_m) or args.coverage_padding_m < 0):
        cli.error("Use a valid field of view, ground elevation and nonnegative coverage padding")
    if (args.ground_gap_fill_m is not None
            and (not math.isfinite(args.ground_gap_fill_m) or args.ground_gap_fill_m >= args.ground_elevation_m)):
        cli.error("--ground-gap-fill-m needs an elevation below the coverage ground plane")
    required = camera_bounds(frames, fovy, width / height, near, far, args.ground_elevation_m, 0)
    padded = camera_bounds(frames, fovy, width / height, near, far,
                           args.ground_elevation_m, args.coverage_padding_m)
    if args.include_osm_bounds is not None:
        existing = osm_bounds(args.include_osm_bounds)
        if existing is None:
            cli.error("--include-osm-bounds needs an OSM XML extract with declared bounds")
        padded = (min(padded[0], existing[0]), min(padded[1], existing[1]),
                  max(padded[2], existing[2]), max(padded[3], existing[3]))
    if args.bounds_only:
        print(json.dumps({"footprint_bbox": required, "download_bbox": padded}))
        return
    if not args.classpath:
        cli.error("--classpath is required to render")
    if args.output.exists():
        cli.error("Output directory already exists")
    if not args.osm.exists() and args.download_osm:
        if args.osm.suffix.lower() != ".osm":
            cli.error("The downloaded extract needs an .osm destination")
        print(f"Downloading OSM coverage {padded}", flush=True)
        download_osm(args.osm, padded, args.overpass_url)
    if not args.osm.is_file():
        cli.error("OSM input is missing; supply an extract or use --download-osm")
    available = osm_bounds(args.osm)
    coverage_status = ("unverified" if available is None else
                       "covered" if covers(available, required) else "outside_extract")
    if coverage_status != "covered":
        print(f"OSM coverage {coverage_status}: extract={available}, camera footprint={required}", flush=True)
    args.output.mkdir(parents=True)
    focal = height / (2 * math.tan(math.radians(fovy) / 2))
    java_input = "\n".join(
        " ".join(map(str, frame["position_lat_lon_m"] + frame["look_at_lat_lon_m"]))
        for frame in frames
    )
    log = args.output / "render.log"
    with tempfile.TemporaryDirectory(prefix="o2w-aerial-") as directory:
        staging = Path(directory)
        capture = Path(__file__).with_name("AerialFrames.java")
        fill_args = [] if args.ground_gap_fill_m is None else ["rgb", str(args.ground_gap_fill_m)]
        with log.open("wb") as diagnostics:
            subprocess.run([args.java, "--enable-native-access=ALL-UNNAMED", "-cp", args.classpath,
                            str(capture), str(args.osm.resolve()), directory,
                            str(width), str(height), str(fovy), str(near), str(far), *fill_args],
                           input=java_input.encode("utf-8"), stdout=diagnostics,
                           stderr=subprocess.STDOUT, check=True)
        projected = (staging / "projected.csv").read_text().splitlines()
        depth = staging / "depth.raw"
        if (len(projected) != count + 1 or len(list(staging.glob("*.png"))) != count
                or depth.stat().st_size != width * height * count * 2):
            raise RuntimeError("RGB, depth and camera frame counts differ")
        for frame, line in zip(frames, projected[1:], strict=True):
            values = [float(value) for value in line.rstrip(",").split(",")]
            for key, offset in (("eye_xyz", 0), ("look_at_xyz", 3), ("up_xyz", 6)):
                frame[key] = values[offset:offset + 3]
        subprocess.run([args.ffmpeg, "-v", "error", "-framerate", str(args.fps),
                        "-i", str(staging / "%06d.png"), "-c:v", "libx264", "-crf", "23",
                        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                        str(args.output / "reference.mp4")], check=True)
        subprocess.run([args.ffmpeg, "-v", "error", "-f", "rawvideo", "-pixel_format", "gray16le",
                        "-video_size", f"{width}x{height}", "-framerate", str(args.fps),
                        "-i", str(depth), "-c:v", "ffv1", str(args.output / "depth.mkv")], check=True)
    verify_video(args.ffmpeg, args.output / "reference.mp4", count)
    verify_video(args.ffmpeg, args.output / "depth.mkv", count)

    messages = log.read_text(encoding="utf-8", errors="replace").splitlines()
    errors = list(dict.fromkeys(line for line in messages if re.match(r"^(ERROR|FATAL)(?:\[|:)", line)))
    metadata = {
        "lod": 4, "surface_only": True, "fps": args.fps, "resolution": [width, height],
        "frame_count": count, "source_sha256": sha256(args.osm),
        "reference_sha256": sha256(args.output / "reference.mp4"),
        "intrinsics": {"fx": focal, "fy": focal, "cx": width / 2, "cy": height / 2,
                       "near_m": near, "far_m": far},
        "world_coordinates": "OSM2World projected meters, X east, Y up, Z north",
        "projection_origin_lat_lon": list(map(float, projected[0].split(","))),
        "ground_gap_fill_elevation_m": args.ground_gap_fill_m,
        "coverage": {"status": coverage_status, "declared_osm_bbox": available,
                     "footprint_bbox": required, "suggested_download_bbox": padded,
                     "ground_elevation_m": args.ground_elevation_m,
                     "padding_m": args.coverage_padding_m},
        "depth": {"kind": "camera_axis_z", "meters_per_unit": 0.1, "background": 65535},
        "frames": frames, "quality": {"status": "review_required" if errors or coverage_status != "covered" else "pass",
                                     "distinct_geometry_errors": errors},
    }
    (args.output / "capture.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(f"{args.output}: {count} RGB/depth frames, quality={metadata['quality']['status']}", flush=True)


if __name__ == "__main__":
    main()
