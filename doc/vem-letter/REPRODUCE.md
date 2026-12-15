# Vision Earth Model · Matched video comparisons

The paper, visual atlas and [project gallery](https://likaiucas.github.io/vem-project/#references) share one selection in `scripts/vem_pairs.json`. Each site has one proxy, one output without a photo, one output with a photo and the photo actually submitted. The four file hashes identify the inputs and results even if filenames repeat. The published gallery manifest maps original paths to media URLs.

| Site | Retained sequence | Role of the photo |
| --- | --- | --- |
| Cologne Cathedral | Corrected pullback | Closer view of masonry and station |
| Arc de Triomphe | Original nadir pass | IGN overhead image of the junction |
| Sydney Opera House | Expanded harbour traverse | Tiles and podium, viewed from the opposite side |
| Liège B3 | Cycling | Façade materials from another angle |
| Brussels Atomium | Wide drive | Surface detail from a portrait photograph |

The Eiffel runs used different proxy files. The Luxembourg platform walk lacks a completed video-only output. Earlier Arc, Sydney and Brussels alternatives remain in the download archive. Single-image requests are outside the video comparison.

## Rebuild from the research workspace

The public source tree omits private API receipts, generated media, weights and evaluation rasters. The complete workspace additionally contains the original captures, generation records and cached IGN imagery. No generation request is required. Use Python 3.11 or later with OpenCV, NumPy, PyTorch, torchvision, LPIPS, Pillow, ReportLab and PyMuPDF. The LaTeX build uses IEEEtran and Tectonic. LPIPS can fetch weights on first use.

1. Run `python scripts/grsl_paired.py` to verify source hashes and completed receipts and compute frame scores. The output directory is `regional-landmarks/grsl/paired`. For archives prepared before image inputs were supported, the image list is absent in the video-only record. A recorded photo must have the exact approved digest. Task identifiers are checked against available query receipts. Never publish the receipts.
2. Run `python scripts/grsl_real_control.py` for the two-epoch shift control. It uses the same Arc camera and the two historical mosaics. Run `python scripts/grsl_plot.py` and `python scripts/grsl_figures.py`. The latter writes 75 video samples, five submitted photos, seven stills and six orthophoto crops under `doc/vem-letter/paired-tiff`. It also generates four 600 dpi plates and the five-page atlas. The source CSV records the frame indices and original file hashes. Use `--reuse` only with the matching TIFF masters.
3. Compile `doc/vem-letter/main.tex` alongside its figures. Run `python scripts/vem_pages.py` from the repository root and then `python scripts/verify_vem_pairs.py` to check website assets, source pixels, frame indices, paper scores and exported PDFs.
4. The earlier six-video scripts and files outside the paired output directory document exploratory experiments. They are not the reported paired comparison.

## Interpretation

All paired videos share 120 chronological samples per output at 24 Hz. Scores are averaged within clips. The paper multiplies adjusted CPS by 100. Reversal pairs frame i with output frame 119−i. Each of the five proxy sequences contributes five unique times to the translation check. Prompt wording and sampling may differ. No causal inference is intended.

Only the Arc has compatible independent ground-plane crops. The IGN 2011–2015 mosaic is reserved for evaluation. The later layer may share imagery with the submitted photo. The Sydney conditioning photograph cannot serve as independent evidence of perceptual accuracy. Photographs are appearance cues, not pixel-aligned truth. [Image sources and licenses](https://likaiucas.github.io/vem-project/#credits) are listed on the gallery. Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
