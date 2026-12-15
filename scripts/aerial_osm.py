"""Compute and fetch OSM coverage for a perspective aerial capture."""

import math
from pathlib import Path
import tempfile
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET


DEFAULT_OVERPASS = "https://www.overpass-api.de/api/interpreter"
BOUNDS_FIELDS = ("minlat", "minlon", "maxlat", "maxlon")


def camera_bounds(frames, fovy, aspect, near, far, ground, padding):
    """Return the padded bounds of the view frustums intersected with a ground plane."""
    lat0, lon0, _ = frames[0]["position_lat_lon_m"]
    scale = 40075016.686 * math.cos(math.radians(lat0)) / (2 * math.pi)

    def mercator(lat):
        return math.asinh(math.tan(math.radians(lat)))

    north0 = mercator(lat0)

    def project(geo):
        lat, lon, height = geo
        return (math.radians(lon - lon0) * scale, height, (mercator(lat) - north0) * scale)

    def cross(a, b):
        return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])

    def unit(v):
        length = math.hypot(*v)
        if not length:
            raise ValueError("Camera position and look-at cannot be identical")
        return tuple(x / length for x in v)

    # Intersect every edge of the near/far-clipped frustum. This also covers
    # views where some corner rays point above the horizon.
    edges = [(layer + i, layer + (i + 1) % 4) for layer in (0, 4) for i in range(4)]
    edges.extend((i, i + 4) for i in range(4))
    half_height = math.tan(math.radians(fovy) / 2)
    footprint = []
    for frame in frames:
        eye = project(frame["position_lat_lon_m"])
        target = project(frame["look_at_lat_lon_m"])
        forward = unit(tuple(t - p for t, p in zip(target, eye)))
        up_hint = (0, 0, 1) if forward[0] == forward[2] == 0 else (0, 1, 0)
        right = unit(cross(forward, up_hint))
        up = cross(right, forward)
        corners = [
            tuple(e + depth * (f + half_height * (aspect * x * r + y * u))
                  for e, f, r, u in zip(eye, forward, right, up))
            for depth in (near, far) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))
        ]
        for i, j in edges:
            start, end = corners[i], corners[j]
            a, b = start[1], end[1]
            if a == ground:
                footprint.append((start[0], start[2]))
            if b == ground:
                footprint.append((end[0], end[2]))
            if (a < ground < b) or (b < ground < a):
                ratio = (ground - a) / (b - a)
                footprint.append(tuple(start[k] + ratio * (end[k] - start[k]) for k in (0, 2)))
    if not footprint:
        raise ValueError("The camera frustums do not intersect the selected ground elevation")

    east, north = zip(*footprint)
    south = math.degrees(math.atan(math.sinh(north0 + (min(north) - padding) / scale)))
    north_bound = math.degrees(math.atan(math.sinh(north0 + (max(north) + padding) / scale)))
    west = lon0 + math.degrees((min(east) - padding) / scale)
    east_bound = lon0 + math.degrees((max(east) + padding) / scale)
    if not -180 <= west < east_bound <= 180 or any(
            abs(frame["position_lat_lon_m"][1] - lon0) > 180
            or abs(frame["look_at_lat_lon_m"][1] - lon0) > 180 for frame in frames):
        raise ValueError("OSM coverage across the antimeridian requires separate regional captures")
    # Round outwards so the requested bounds never shrink.
    return tuple(fn(value * 10**7) / 10**7 for fn, value in zip(
        (math.floor, math.floor, math.ceil, math.ceil), (south, west, north_bound, east_bound)))


def osm_bounds(path):
    if path.suffix.lower() != ".osm":
        return None
    with path.open("rb") as stream:
        for _, element in ET.iterparse(stream, events=("start",)):
            if element.tag == "bounds":
                return tuple(float(element.attrib[key]) for key in BOUNDS_FIELDS)
            if element.tag in {"node", "way", "relation"}:
                break
    return None


def covers(available, required):
    return all(available[i] <= required[i] + 1e-7 for i in (0, 1)) and all(
        available[i] >= required[i] - 1e-7 for i in (2, 3))


def download_osm(path, bounds, endpoint):
    bbox = ",".join(f"{coordinate:.7f}" for coordinate in bounds)
    query = (f"[out:xml][timeout:45][bbox:{bbox}];"
             "(node;way;rel[type=building];rel[type=multipolygon];)->.selected;"
             "(.selected;.selected >>;);out body;")
    request = Request(endpoint + "?" + urlencode({"data": query}),
                      headers={"User-Agent": "OSM2World aerial capture"})
    with urlopen(request, timeout=65) as response:
        root = ET.parse(response).getroot()
    if root.tag != "osm" or root.find("remark") is not None:
        raise ValueError("Overpass returned an incomplete or invalid OSM response")
    elements = {tag: {element.get("id") for element in root.findall(tag)}
                for tag in ("node", "way", "relation")}
    if not elements["node"]:
        raise ValueError("Overpass returned no nodes for the camera footprint")
    for way in root.findall("way"):
        if any(node.get("ref") not in elements["node"] for node in way.findall("nd")):
            raise ValueError(f"Overpass returned incomplete way {way.get('id')}")
    for relation in root.findall("relation"):
        if any(member.get("ref") not in elements[member.get("type")] for member in relation.findall("member")):
            raise ValueError(f"Overpass returned incomplete relation {relation.get('id')}")
    for old in root.findall("bounds"):
        root.remove(old)
    root.insert(0, ET.Element("bounds", dict(zip(BOUNDS_FIELDS, (f"{value:.7f}" for value in bounds)))))
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        staged = Path(stream.name)
        try:
            ET.ElementTree(root).write(stream, encoding="utf-8", xml_declaration=True)
            stream.close()
            staged.replace(path)
        finally:
            stream.close()
            staged.unlink(missing_ok=True)
