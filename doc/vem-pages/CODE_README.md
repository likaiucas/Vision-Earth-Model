# Vision Earth Model

A code-driven world model grounded in an Earth Proxy.

[Project gallery](https://likaiucas.github.io/vem-project/) · [Reference photo comparisons](https://likaiucas.github.io/vem-project/#references) · [Paper draft](https://github.com/likaiucas/vem-project/blob/main/main.pdf) · [Media repository](https://github.com/likaiucas/vem-project)

The Earth Proxy maps OpenStreetMap features to 3D geometry, executes camera paths and scripted actors, and renders observations with depth and semantic labels. An optional generation step synthesizes appearance. Generated video can deviate from the requested camera path. Validate projected labels before transferring them.

## Getting started

This snapshot includes the modified OSM2World renderer and the VEM scripts. Build with a JDK and Maven from the repository root.

```sh
mvn package
python -m unittest discover -s scripts -p "test_aerial_osm.py"
python scripts/aerial_render.py --help
python scripts/street_tour.py --help
```

Use Python 3.11 or later and FFmpeg for capture. See [aerial rendering](doc/aerial-rendering.md) for classpath setup, map coverage, RGB and depth, semantic labels, and optional generation. The example trajectories are in `examples/aerial`. Street routes in `examples/street` refer to OSM way IDs and require corresponding map extracts.

```sh
python scripts/street_tour.py scene.osm examples/street/liege-b3.json out/liege --classpath "<desktop-runtime-classpath>" --fps 24
```

Generation may incur charges. Set QUICKROUTER_API_KEY only in the local environment if explicitly using the optional API. Never commit credentials or request and response logs.

## Evaluation and gallery

See [reproduction notes](doc/vem-letter/REPRODUCE.md) for the two evaluation protocols. Media and generated artifacts live outside this source snapshot. The evaluation scripts require the archived experiments and the gallery builder expects the full local media tree. The standalone display site already contains its compiled assets and needs no Python or API credentials.

The gallery, manuscript and atlas share [one matched pair per route](scripts/vem_pairs.json) for Cologne, Paris, Sydney, Liège and Brussels. Older runs, the Eiffel orbit and the Luxembourg platform walk remain in the media archive. The corrected Cologne pullback retains both towers.

## Upstream and credits

Based on [OSM2World](https://github.com/tordanik/OSM2World) at revision `bfa31d7c73195ca6587b59f88616273001dbcdc6` with local changes to scene construction, surface filtering, building parts, rendering and tests. See [the upstream README](README-OSM2World.md) and [license](LICENSE.txt). Retain applicable upstream and third-party notices. This source snapshot does not grant rights to third-party imagery, model weights or generated media.

Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).

