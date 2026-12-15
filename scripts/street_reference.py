"""Prepare photo search terms and rank reviewed photos against an OSM street-tour frame."""

import argparse
import json
import math
from pathlib import Path
import unicodedata
from xml.etree import ElementTree as ET

from street_tour import route_positions


def tags(element):
    return {tag.get("k"): tag.get("v") for tag in element.findall("tag")}


def normalize(text):
    text = unicodedata.normalize("NFKD", text.casefold())
    return " ".join("".join(c for c in word if not unicodedata.combining(c)) for word in text.split())


def bearing(origin, point):
    north = point[0] - origin[0]
    east = (point[1] - origin[1]) * math.cos(math.radians(origin[0]))
    return math.degrees(math.atan2(east, north)) % 360


def angle_difference(a, b):
    return abs((a - b + 180) % 360 - 180)


def object_position(root, element, nodes):
    if element.tag == "node":
        return nodes[element.get("id")]
    if element.tag == "way":
        points = [nodes[n.get("ref")] for n in element.findall("nd")]
    else:
        outlines = [root.find(f"way[@id='{member.get('ref')}']") for member in element.findall("member")
                    if member.get("type") == "way" and member.get("role") in {"outer", "outline"}]
        points = [nodes[n.get("ref")] for way in outlines if way is not None for n in way.findall("nd")]
    if not points:
        raise ValueError("Cannot locate the selected OSM object")
    return tuple((min(axis) + max(axis)) / 2 for axis in zip(*points))


def search_plan(osm, annotations, object_id):
    root = ET.parse(osm).getroot()
    type_codes = {"w": "way", "r": "relation", "n": "node"}
    prefix, ref = object_id[0], object_id[1:]
    element = root.find(f"{type_codes[prefix]}[@id='{ref}']")
    if element is None:
        raise ValueError(f"OSM object {object_id} is missing from the extract")
    place = tags(element)
    name_fields = ("name", "short_name", "official_name", "alt_name", "loc_name")
    names = [place[key] for key in name_fields if key in place]
    names.extend(value for key, value in place.items() if key.startswith("name:"))
    names = list(dict.fromkeys(names))
    if not names:
        raise ValueError(f"OSM object {object_id} has no name tags")
    nodes = {n.get("id"): (float(n.get("lat")), float(n.get("lon"))) for n in root.findall("node")}
    route = annotations["route"]
    positions = list(route_positions(root, nodes, route, annotations["fps"], len(annotations["frames"])))
    key = f"osm-{object_id}/building"
    visible = []
    for frame in annotations["frames"]:
        box = frame["static_bbox_2d_xyxy_px"].get(key)
        if box:
            x0, y0, x1, y1 = box
            visible.append((frame["frame_index"], (x1 - x0) * (y1 - y0), box))
    if not visible:
        raise ValueError(f"No projected building box for {object_id}")
    best = max(area for _, area, _ in visible)
    representative = [entry for entry in visible if entry[1] >= best * .8]
    index, _, box = representative[len(representative) // 2]
    camera = positions[index]
    landmark = object_position(root, element, nodes)
    side_bearing = bearing(landmark, camera)
    side = ("north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest")[
        round(side_bearing / 45) % 8]
    road = tags(root.find(f"way[@id='{route['way_id']}']")).get("name", "")
    city = place.get("addr:city", "")
    name = place.get("short_name") or names[0]
    locality = " ".join(filter(None, (city, f'"{road}"' if road else "")))
    return {
        "osm_id": object_id, "osm_url": f"https://www.openstreetmap.org/{type_codes[prefix]}/{ref}",
        "names": names, "city": city, "street": road,
        "sources_in_osm": {k: place[k] for k in ("wikidata", "wikimedia_commons", "image", "website") if k in place},
        "frame_index": index, "camera_lat_lon": camera[:2], "landmark_lat_lon": landmark,
        "camera_heading_deg": round(bearing(camera[:2], camera[3:5]), 1),
        "landmark_view_bearing_deg": round(side_bearing, 1), "landmark_view_side": side,
        "bbox_2d_xyxy_px": box,
        "queries": [f'"{name}" {locality} {side} facade photo',
                    f'"{names[0]}" {city} street elevation photo',
                    f'"{name}" {locality} plan vue aérienne'],
    }


def rank_photos(plan, candidates):
    ranked = []
    for item in candidates:
        title = normalize(item["title"])
        name_match = next((name for name in plan["names"] if normalize(name) in title), None)
        exact_object = item.get("osm_id") == plan["osm_id"]
        evidence = item.get("visual_evidence", [])
        camera = item.get("camera_lat_lon")
        angle = None
        if camera:
            view = bearing(plan["landmark_lat_lon"], camera)
            angle = round(angle_difference(view, plan["landmark_view_bearing_deg"]), 1)
        view_match = item.get("facade") == plan["landmark_view_side"] or (
            angle is not None and angle <= 30 and item.get("facade") is None)
        if exact_object and evidence and view_match and item["kind"] == "street":
            role = "view_reference"
        elif exact_object and evidence and item["kind"] in {"street", "construction", "detail"}:
            role = "material_reference"
        elif exact_object and evidence and item["kind"] == "aerial":
            role = "layout_reference"
        else:
            role = "exclude"
        ranked.append({**item, "name_match": name_match, "view_angle_difference_deg": angle, "role": role})
    order = {"view_reference": 0, "material_reference": 1, "layout_reference": 2, "exclude": 3}
    return sorted(ranked, key=lambda item: (order[item["role"]],
                   -len(item.get("visual_evidence", [])),
                   item["view_angle_difference_deg"] if item["view_angle_difference_deg"] is not None else 180))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("scene", type=Path, help="Directory with scene.osm and tour/annotations.json")
    cli.add_argument("object_id", help="OSM object such as w951219466")
    cli.add_argument("--candidates", type=Path, help="JSON list of source and visual review records")
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    annotations = json.loads((args.scene / "tour/annotations.json").read_text(encoding="utf-8"))
    plan = search_plan(args.scene / "scene.osm", annotations, args.object_id)
    if args.candidates:
        candidates = json.loads(args.candidates.read_text(encoding="utf-8"))
        plan["references"] = rank_photos(plan, candidates)
    args.output.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
