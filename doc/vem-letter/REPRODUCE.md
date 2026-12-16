# Vision Earth Model · Matched video comparisons

The paired comparison covers Cologne, the Arc de Triomphe and Sydney. The Eiffel Tower appears in the annotation and single-image figures as an additional example. The [project gallery](https://likaiucas.github.io/vem-project/#references) and atlas also include Liège and Brussels. The paper uses the `PAPER_AERIAL` subset of `scripts/vem_pairs.json` defined in `scripts/vem_pairs.py`. Each site has one camera sequence, one output without a photo, one output with a photo and the photo actually submitted. Four pairs use one byte-identical proxy file. Brussels uses two encodings of the same rendered frames. Each file has its own path and SHA-256 digest. The published gallery manifest maps original paths to media URLs.

| Site | Retained sequence | Role of the photo |
| --- | --- | --- |
| Cologne Cathedral | Corrected pullback | Closer view of masonry and station |
| Arc de Triomphe | Original nadir pass | IGN overhead image of the junction |
| Sydney Opera House | Expanded harbour traverse | Tiles and podium, viewed from the opposite side |
| Liège B3 | Cycling | Façade materials from another angle |
| Brussels Atomium | Driving, video-only rerun | Surface detail from a portrait photograph |

For Brussels, the original video-only rerun was selected after checking an earlier output in which the oncoming car exited too soon. The revised prompt names the camera motion and passing times. The displayed proxy is `proxy` (video-only input). The photo run uses `proxy_with`. For each of the 120 decoded frames in each stream, we find the closest frame among the 60 original 12 Hz tour frames by absolute pixel differences on a 160 × 90 BGR grid. Both match frame floor(i/2) throughout, using zero-based indices. Each output is scored against its own submitted encoding. The translation check uses `proxy` once per route. This selection and the different prompts preclude a causal interpretation.

The [Eiffel orbit](https://likaiucas.github.io/vem-project/#ref-eiffel) has different proxies for the two archived runs, with different river geometry. Each output is displayed with its own archived input. Neither orbit contributes to the paired scores. The Luxembourg platform walk lacks a completed video-only output. Earlier Arc, Sydney and Brussels alternatives remain in the download archive. Single-image requests are outside the video comparison.

## Rebuild from the research workspace

The public source tree omits private API receipts, generated media, weights and evaluation rasters. The complete workspace additionally contains the original captures, generation records and cached IGN imagery. No generation request is required. Use Python 3.11 or later with OpenCV, NumPy, PyTorch, torchvision, LPIPS, Pillow, ReportLab, PyMuPDF and imageio-ffmpeg. The LaTeX build uses IEEEtran and Tectonic. LPIPS can fetch weights on first use.

1. Run `python scripts/grsl_paired.py` to verify source hashes and completed receipts and compute frame scores. The output directory is `regional-landmarks/grsl/paired`. For archives prepared before image inputs were supported, the image list is absent in the video-only record. A recorded photo must have the exact approved digest. Task identifiers are checked against available query receipts. Never publish the receipts.
2. Run `python scripts/grsl_real_control.py` for the two-epoch shift control. It uses the same Arc camera and the two historical mosaics. Run `python scripts/grsl_plot.py` and `python scripts/grsl_figures.py`. The latter writes 80 video samples (including five from the second Brussels encoding), five submitted photos, seven stills and six orthophoto crops under `doc/vem-letter/paired-tiff`. It also generates four 600 dpi plates and the five-page atlas. The source CSV records the frame indices and original file hashes. Use `--reuse` only with the matching TIFF masters.
3. Run `python scripts/vem_overview.py` for Fig. 1. This step needs only ReportLab, PyMuPDF and Pillow. It draws the schematic in `doc/vem-letter/figures/vem-overview.pdf` as vector paths and embedded text, then renders `doc/vem-letter/paired-tiff/plate-vem-overview.tif` at 600 dpi with lossless LZW compression. The schematic does not use experimental frames.
4. Run `python scripts/vem_labels.py` to build Fig. 3 and the synchronized previews. This uses the local capture archive and the street tour annotations. It writes `figures/labels.pdf` and a 600 dpi `paired-tiff/plate-labels.tif` under `doc/vem-letter`.
5. Compile `doc/vem-letter/main.tex` alongside its figures. Run `python scripts/vem_pages.py` from the repository root and then `python scripts/verify_vem_pairs.py` to check website assets, source pixels, frame indices, paper scores and exported PDFs.

The earlier six-video scripts and files outside the paired output directory document exploratory experiments. They are outside the reported paired comparison.

## Scene programming

The [station event](https://likaiucas.github.io/vem-project/#events) illustrates how the coding agent combines actors, motion and a camera in a single program. In the source repository, see `examples/street/luxembourg-gare.json`, `scripts/street_tour.py` and `scripts/StreetTour.java`. The scene file selects paths on the map, a lead walker, two other pedestrians, a train and camera offsets. The Python program samples positions and camera keyframes. Java constructs the meshes and renders the actors in the mapped scene. The agent writes the scenario before playback. Actor trajectories follow the program without responding to other actors.

With the corresponding map extract and desktop runtime, run

```sh
python scripts/street_tour.py scene.osm examples/street/luxembourg-gare.json out/station --classpath "<desktop-runtime-classpath>" --fps 12 --seconds 5
```

The train starts at 4.8 m/s and reaches zero at the last sampled state, 59/12 s. Its programmed distance is 11.8 m. The camera follows the lead walker. Changing the train speed leaves this walk and the camera track unchanged. The preview repeats each state twice. The three panels show the same frame, projected boxes and actor tracks. The displayed speeds and distances use the programmed motion law. Distances in the projected coordinates may differ slightly. The station example has no paired H3 baseline and contributes no aerial scores.

## Replaying the waypoint edit in Figure 3

Run the following from the repository root with NumPy and OpenCV. The first command measures the two archived 640 × 360 renders in `doc/vem-letter/arc-edit` without a generator or a map download. The second command renders both views again with the desktop runtime and an Arc map extract.

```sh
python -c "from pathlib import Path; import sys; sys.path.insert(0, 'scripts'); from vem_flight_edit import measure; print(measure(Path('doc/vem-letter/arc-edit')))"
python scripts/vem_flight_edit.py arc-de-triomphe-render.osm examples/aerial/arc-de-triomphe-nadir-v2-trajectory.json out/arc-edit --classpath "<desktop-runtime-classpath>"
```

The script samples the level trajectory at frame 60, changes the final elevation in meters with `end_position[2] = 195`, then resamples frame 60 using the same 24 Hz interpolation. Both views share the map, horizontal track, look-at targets and 43° vertical field of view. Only these two midpoint views are rendered for the edit experiment. The H3 comparisons retain their original level-flight input.

Images 000000 and 000001 correspond to the level and descending programs at 2.5 s. The depth file contains two little-endian unsigned 16-bit planes in the same order, with 0.1 m per unit. The red eight-connected building component at pixel (320, 180) covers 2316 and 4498 pixels, with median depths of 348 and 248 m. As a projection check the area ratio is 1.94, close to the inverse squared depth prediction of 1.97 for a horizontal roof. The depth color ranges in the figure differ by 100 m so that the relief remains visible. Inspect the numeric depths to compare absolute distances.

The map and trajectory digests are recorded in `arc-edit/pair.json`. A newer map or different renderer may give different counts. The archived map contains geometry warnings for some surrounding features. The edited pair is a fresh proxy render, independent of the archived 120-frame video streams. Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).

## Single images

Figure 4 and the gallery use the same still pairs in `scripts/vem_stills.json`. Sydney uses the second pose of the original three-view route (2 s, bearing 250 degrees, vertical field of view 38 degrees). The surface-only LOD4 pass uses the expanded map, restored podium and ground fill at -0.3 m. Its exact RGB input and original Gemini JPEG are pinned to the generation record in `sydney-still-surface-v4/capture.json`. The semantic pass checks that the lower-left water contains no tunnel road. The historical images and their synthetic bridge are excluded from the selected pairs. The video comparison is unchanged.

## Synchronized annotations

[Browse labels](https://likaiucas.github.io/vem-project/#labels-arc) for the five paired routes and the additional Eiffel Tower orbit. Each preview packs RGB and its two annotation panels into a single 1920 × 360 frame. The MP4 preview uses lossy compression. For measurements use the RGB, JSON and lossless FFV1 files linked under the viewer.

* The four aerial renders use the exact RGB, semantic masks, depth and camera metadata pinned in `scripts/vem_captures.json`. The builder validates each file digest and checks the map, intrinsics, poses and frame times against the corresponding camera path. It keeps the generation inputs separate in `scripts/vem_pairs.json`. Axial depth is an unsigned 16-bit value in 0.1 m units. Mask out 65535 before scaling. The JSON contains the semantic palette and ground fill elevation.
* Sydney uses `sydney-harbour-podium-v4` with the restored base and floor-attached pedestrian areas. Render `sydney-harbour-expanded.osm` with `sydney-harbour-traverse-trajectory.json` and `--ground-gap-fill-m -0.3`, then run `aerial_semantics.py` with the same extract. This is a modeled surface, including the filled gaps. The two podium areas now produce geometry, but other map warnings remain, including a staircase. The Eiffel labels use `eiffel-ground-filled`. These label passes postdate the historical generator inputs. They are not pixel labels for the earlier renders or the H3 outputs.
* Each street display frame i maps to source state floor(i/2). JSON includes the explicit index map, intrinsics, poses, actor IDs, projected boxes, 3D bounds, positions and headings. Local axes are east, up and north in meters. The renderer clips projected boxes without testing occlusion. An actor track can continue outside the field of view. Riders and bicycles have separate boxes and share the same anchor.

Both types of labels describe the programmed proxy. Generated imagery can shift boundaries, change motion or introduce objects. Validate alignment before using these labels for generated pixels.

## Interpretation

The paper uses six clips with 120 chronological samples each at 24 Hz, giving 720 frame comparisons. Table III averages horizontal shifts over 15 source frames, five per aerial route. Use only the three aerial site keys when reading the full gallery CSVs. Scores are averaged within clips. The paper multiplies adjusted CPS by 100. Reversal pairs frame i with output frame 119−i. Prompt wording and sampling may differ. No causal inference is intended.

Only the Arc has compatible independent ground-plane crops. The IGN 2011–2015 mosaic is reserved for evaluation. The later layer may share imagery with the submitted photo. The Sydney conditioning photograph cannot serve as independent evidence of perceptual accuracy. Photographs are appearance cues, not pixel-aligned truth. [Image sources and licenses](https://likaiucas.github.io/vem-project/#credits) are listed on the gallery. Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
