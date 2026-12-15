"""Render lossless OSM-derived class labels and a browser preview for an aerial capture."""

import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile

from aerial_render import sha256, verify_video


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("osm", type=Path)
    cli.add_argument("capture", type=Path)
    cli.add_argument("--classpath", required=True)
    cli.add_argument("--java", default=os.environ.get("O2W_JAVA", "java"))
    cli.add_argument("--ffmpeg", default=os.environ.get("O2W_FFMPEG", "ffmpeg"))
    args = cli.parse_args()
    manifest = json.loads((args.capture / "capture.json").read_text(encoding="utf-8"))
    if sha256(args.osm) != manifest["source_sha256"]:
        cli.error("The OSM extract must match the original reference capture")
    width, height = manifest["resolution"]
    intrinsics = manifest["intrinsics"]
    ground_fill = manifest.get("ground_gap_fill_elevation_m")
    fill_args = [] if ground_fill is None else [str(ground_fill)]
    fovy = math.degrees(2 * math.atan(height / (2 * intrinsics["fy"])))
    java_input = "\n".join(
        " ".join(map(str, frame["position_lat_lon_m"] + frame["look_at_lat_lon_m"]))
        for frame in manifest["frames"]
    )
    with tempfile.TemporaryDirectory(prefix="o2w-semantic-") as directory:
        capture = Path(__file__).with_name("AerialFrames.java")
        log = args.capture / "semantics.log"
        with log.open("wb") as diagnostics:
            subprocess.run([args.java, "--enable-native-access=ALL-UNNAMED", "-cp", args.classpath,
                            str(capture), str(args.osm.resolve()), directory, str(width), str(height),
                            str(fovy), str(intrinsics["near_m"]), str(intrinsics["far_m"]), "semantic", *fill_args],
                           input=java_input.encode("utf-8"), stdout=diagnostics,
                           stderr=subprocess.STDOUT, check=True)
        count = manifest["frame_count"]
        if len(list(Path(directory).glob("*.png"))) != count:
            raise RuntimeError("Semantic capture has a different frame count from the reference")
        encoder = [args.ffmpeg, "-v", "error", "-framerate", str(manifest["fps"]),
                   "-i", str(Path(directory) / "%06d.png")]
        for filename, options in (
            ("semantics.mkv", ["-c:v", "ffv1", "-pix_fmt", "bgr0"]),
            ("semantics.mp4", ["-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p",
                               "-movflags", "+faststart"]),
        ):
            output = args.capture / filename
            subprocess.run(encoder + options + ["-y", str(output)], check=True)
            verify_video(args.ffmpeg, output, count)
    print(f"{args.capture}: {count} semantic frames", flush=True)


if __name__ == "__main__":
    main()
