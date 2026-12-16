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

## Optional video generation

Local rendering, annotations and the gallery work without an API account. Generating a realistic video may incur charges. Use an H3-compatible service that you trust with your reference video and any submitted photos.

Supply both values in your own terminal session. There is no built-in server or token.

| Environment variable | What to enter |
| --- | --- |
| `VEM_API_BASE_URL` | The HTTPS prefix from your provider, including its API path and version. Take the submission URL and remove `/video_generation` and the query string. |
| `VEM_API_TOKEN` | Your own token alone. The client adds the Bearer authorization header. |

The client appends `/video_generation?sort=success_rate` for submission and `/query/video_generation/{task_id}` for polling. Your service must support these routes and the MiniMax-H3 payload. Choose one of the following setups. The prompts keep the token out of shell history.

**PowerShell**

```powershell
$env:VEM_API_BASE_URL = Read-Host 'Your HTTPS API prefix'
$secret = Read-Host 'Your API token' -AsSecureString
$env:VEM_API_TOKEN = [System.Net.NetworkCredential]::new('', $secret).Password
Remove-Variable secret
```

**Bash**

```bash
read -r -p 'Your HTTPS API prefix: ' VEM_API_BASE_URL
read -r -s -p 'Your API token: ' VEM_API_TOKEN
printf '\n'
export VEM_API_BASE_URL VEM_API_TOKEN
```

After rendering a capture, replace `out/area` below with its directory. Run this command only when ready to submit a paid task.

```sh
python scripts/aerial_generate.py out/area --prompt "Render daylight aerial footage following the reference camera."
```

Use the same account, API prefix and capture directory to resume an existing task. Keep the local receipt until completion. The script reads process environment variables directly. It does not load a dotenv file. Keep credentials, response files and logs out of version control. When finished, close the terminal session or unset both variables.

## Evaluation and gallery

See [reproduction notes](doc/vem-letter/REPRODUCE.md) for the two evaluation protocols. Media and generated artifacts live outside this source snapshot. The evaluation scripts require the archived experiments and the gallery builder expects the full local media tree. The standalone display site already contains its compiled assets and needs no Python or API credentials.

The paper reports [three matched aerial pairs](scripts/vem_pairs.json) in Cologne, Paris and Sydney. The gallery and atlas also show street routes in Liège and Brussels. The [Eiffel orbit](https://likaiucas.github.io/vem-project/#ref-eiffel) is shown separately because the input renders differ. The [Sydney label preview](https://likaiucas.github.io/vem-project/#labels-sydney) uses the corrected Opera House podium. The corrected Cologne pullback retains both towers.

## Upstream and credits

Based on [OSM2World](https://github.com/tordanik/OSM2World) at revision `bfa31d7c73195ca6587b59f88616273001dbcdc6` with local changes to scene construction, surface filtering, building parts, rendering and tests. See [the upstream README](README-OSM2World.md) and [license](LICENSE.txt). Retain applicable upstream and third-party notices. This source snapshot does not grant rights to third-party imagery, model weights or generated media.

Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).

