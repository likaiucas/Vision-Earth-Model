# Regional aerial captures

Build the desktop runtime, then run the capture script with Python 3.11 or newer, a JDK, and FFmpeg.
Pass the desktop runtime classpath, including its dependencies, to `--classpath`.

```text
python scripts/aerial_render.py area.osm trajectory.json out/area --classpath <desktop-runtime-classpath>
```

The trajectory contains `fov_y` in degrees and a `poses` list. Each pose has `time_seconds`,
`position_lat_lon_m`, and `look_at_lat_lon_m`, with latitude, longitude and elevation in that order.
Frame `i` is evaluated at `i / fps`. The camera interpolates between listed poses and holds the last
pose through the end of the clip. Use `--fps`, `--seconds`, and `--resolution WIDTH HEIGHT` to
override the defaults.

For a new region, add `--download-osm` and give the script a destination ending in `.osm`.
It computes the ground footprint for every rendered pose using the camera's field of view,
aspect ratio and clipping planes. It extends the combined footprint by 130 m by default and
downloads the OSM elements along with the members of building and multipolygon relations.
Use `--bounds-only` to inspect the footprint and download bounds without rendering or fetching data.
Set `--ground-elevation-m` for a region where sea level is a poor approximation, and adjust
`--coverage-padding-m` for relief or tall buildings near the edge. For existing XML extracts,
the script compares the footprint with the declared OSM bounds. Insufficient or undeclared
coverage is recorded for review in `capture.json`.
When extending an existing scene, pass `--include-osm-bounds old.osm` to keep its full
extent alongside the new camera footprint.

For flat scenes with small terrain-mesh gaps, `--ground-gap-fill-m` can add a modeled
ground plane below the mapped surfaces. The plane is clipped to the extract boundary, and
the capture manifest records its elevation. RGB, depth and semantic rendering use the same
plane. Review or mask inferred ground when using the result as measured geometry.

The script renders LOD4 with underground geometry disabled. It exports H.264 RGB, lossless
FFV1 16-bit depth, the projected camera pose for each frame, intrinsics, source and video hashes,
and the render log. Depth is distance along the optical axis, measured in 0.1 m units. Value 65535
is reserved for background. RGB and depth come from the same rasterization.

Inspect `capture.json` and the reference video before requesting a paid conversion.
The script flags logged geometry errors for review, including features outside the camera view.

To export semantic label videos for an existing capture, pass its original OSM extract, capture
directory and the same runtime classpath to `scripts/aerial_semantics.py`. The script checks the
input hash and reuses the capture's camera parameters and frame times. It assigns flat class
colors from scene object types and OSM tags for buildings, roads, rail, water, vegetation, paved
areas, terrain and other mapped objects. These classes reflect the modeled OSM scene.
Use `semantics.mkv` (lossless FFV1) for exact pixel colors and `semantics.mp4` for browser playback.

### Optional generation

Follow the [local setup in the README](../README.md#optional-video-generation) to set `VEM_API_BASE_URL` and `VEM_API_TOKEN` in your terminal. Supply the HTTPS API prefix including the version path. The script appends the submission and polling routes. Both values are required only for generation. The command below can incur charges.

```text
python scripts/aerial_generate.py out/area --prompt "Re-render the reference as daylight aerial footage."
```

By default, the submission script blocks captures
flagged for review. Use `--accept-degraded` only after inspecting the affected geometry.
Once accepted, a task can be resumed by rerunning the same command. If a POST times out before
returning an ID, reconcile the task against the exact input before supplying `--verified-task-id`.
The saved receipt prevents an automatic second POST. The generated appearance video still needs
an alignment check before it can be paired with the source depth as supervised data.
