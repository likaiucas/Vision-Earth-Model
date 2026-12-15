# Vision Earth Model — GRSL working draft

This local research package uses archived clips only. No API credentials or generation requests are needed. It does not reproduce the stochastic generation service. Run commands at the root of the extracted experiment bundle.

## Check results

Run `python scripts/grsl_verify.py` with Python 3.10 or later, without optimization flags. The script checks the archived inputs against SHA-256 digests, validates 720 frame pairs and their reversed controls, recomputes means and checks the displacement tables. It uses the standard library.

## Recompute

The evaluation was run on Windows with Python 3.14, CPU PyTorch 2.15.0, torchvision 0.29.2, lpips 0.1.4, numpy 2.5.5, opencv-python-headless 5.1.0.95, Pillow 13.0.0 and reportlab 5.1.3. Install versions compatible with your Python platform in an isolated environment. The first LPIPS call downloads SqueezeNet 1.1 ImageNet weights through torchvision if absent. The LPIPS linear weights use version 0.1.

1. Optionally run `python scripts/grsl_ortho.py` to check cached IGN mosaics. It downloads a missing file from the public IGN WMS. Service updates may change pixels, so preserve the supplied mosaics.
2. Optionally regenerate chronological CPS with `python scripts/aerial_contours.py --ffmpeg ffmpeg` using FFmpeg with libx264 on PATH. The six CSVs are included. This step also writes diagnostic videos. Compare numerical values if CSV encodings or library versions differ.
3. Run `python scripts/grsl_eval.py` for the LPIPS results, merged frame tables, Arc montage and new input digests. Verify the supplied package first because this replaces hashes.json.
4. Run `python scripts/grsl_controls.py` for reversed CPS and proxy translations, then `python scripts/grsl_real_control.py` for real mosaic translations.
5. Run `python scripts/grsl_plot.py` to update the vector figure. Run the verification script again.

## Data and interpretation

Outputs are in regional-landmarks/grsl. The old and new suffixes correspond to A and B. Each clip CSV contains the first 120 rows paired by zero-based frame index at 24 Hz. The summary uses adjusted CPS times 100. All frame CSV values use native units. The LPIPS columns proxy and generated use the earlier IGN mosaic at the Arc. Later uses the second mosaic. Reverse pairs generated frame i to the earlier crop at 119-i. Real_pair and real_reverse compare the two mosaics, so those columns are identical across Arc runs. time-control.csv compares the proxy to chronological or reversed generated video. The two shift CSVs use horizontal circular translations on a 640 by 360 grid.

The historical IGN layer names identify intervals, not acquisition dates. The earlier layer was obtained after generation. The later layer may share imagery with the Arc B input. Georeferencing assumes locally flat terrain. Sydney and Eiffel LPIPS are cross-view diagnostics only. Different prompts, scene revisions and encoding choices prevent causal interpretation of A versus B. Only two cities, three routes and a single generator are represented.

## Retrieval and conditioning

The three archived B prompts and submitted image digests are recorded in `regional-landmarks/grsl/conditioning.json`. The attached Arc orthophoto (800 by 450) and Eiffel texture reference (800 by 600) are the files actually submitted. The Arc source query describes the larger image before resizing. The Sydney request has an empty image list. It is not an image-conditioned replicate. Arc and Sydney search plans document how the agent formed its queries from a map object and a trajectory. Their source captures can differ from the final encoded request. No Eiffel search plan is inferred retrospectively.

The Eiffel conditioning photo is credited to NateBW, https://commons.wikimedia.org/wiki/File:Aerial_photograph_of_Eiffel_Tower_and_Front_de_Seine,_Paris_2005.jpg under https://creativecommons.org/licenses/by-sa/2.0/ . The supplied image is a reduced context crop. The conditioning images are kept separate from the evaluation references. The training objective discussed in Section V is a proposal and was not used to generate these clips.

## Credits and distribution

Map data © OpenStreetMap contributors, https://www.openstreetmap.org/copyright, rendered using OSM2World. Orthophotos © IGN France, Géoplateforme, layers ORTHOIMAGERY.ORTHOPHOTOS2011-2015 and ORTHOIMAGERY.ORTHOPHOTOS2016-2020. Request URLs, bounds and hashes appear in the three JSON sidecars. Sydney reference by Dietmar Rabich, https://commons.wikimedia.org/wiki/File:Sydney_(AU),_Opera_House_--_2019_--_2896.jpg under https://creativecommons.org/licenses/by-sa/4.0/ . The archived file is a reduced image and is center-cropped during scoring. Synthetic video by MiniMax-H3. The package is for local research review. Check source imagery and generated asset publication rights before public release. The paper still needs author information, author review of AI disclosures and confirmation of all references.

## Visual material and manuscript

Compile main.tex with IEEEtran. Keep figures/sequences.pdf, figures/stills.pdf, figures/arc.pdf and arc-traces.pdf at their supplied relative paths. The working draft was compiled using Tectonic 0.17.0. Each plate embeds decoded pixels from the TIFF masters with vector text. Portable LaTeX builds use these PDF figures so they do not need a TIFF converter.

The separate TIFF archive contains 100 lossless RGB video frames from 10 pairs of streams, seven single-image assets and two projected IGN crops. Four labeled 600 dpi TIFF plates are also included. Their rasterization density does not change the source resolution. The sources.csv file records source filenames, hashes, dimensions, and video frame indices. Each video frame uses its native aspect ratio. Still crops use the same normalized windows in the proxy and output. They are visual details, not verified correspondences.

In the TIFF archive, run `python scripts/grsl_figures.py --reuse` with PyMuPDF, reportlab, Pillow, numpy and OpenCV to rebuild the atlas, figure PDFs and plate TIFFs from the included masters. The paths are relative to the extracted root. To resample the original footage instead, run the same command without --reuse in the full project checkout, where street videos, stills, and Cologne footage are present. If replotting the scores, run grsl_plot.py before the figure script.

Figure 2(b) and atlas page 11 use Cologne pullback frame 60 from the verified H3 input and output. The older single-image test had incomplete tower geometry and is excluded. The atlas supplements the scored routes with Cologne, three street demonstrations, and still images. None of these extra examples enters the six-clip statistics. Video outputs use MiniMax-H3. Still outputs use Gemini 3.1 Flash Image or GPT as labeled. The training proposal in Section V was not used for these images.

