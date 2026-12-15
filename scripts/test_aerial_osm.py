import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from aerial_osm import camera_bounds, covers, download_osm, osm_bounds
from aerial_render import sample_poses


class AerialOsmTest(unittest.TestCase):
    def test_sydney_footprint_exceeds_old_extract(self):
        poses = [
            {"time_seconds": 0, "position_lat_lon_m": [-33.85812, 151.21255, 145],
             "look_at_lat_lon_m": [-33.8571, 151.2151, 21]},
            {"time_seconds": 5, "position_lat_lon_m": [-33.85555, 151.21255, 145],
             "look_at_lat_lon_m": [-33.85673, 151.2151, 21]},
        ]
        frames = list(sample_poses(poses, 24, 120))
        required = camera_bounds(frames, 34, 16 / 9, 5, 6000, 0, 0)
        padded = camera_bounds(frames, 34, 16 / 9, 5, 6000, 0, 130)
        first = camera_bounds(frames[:1], 34, 16 / 9, 5, 6000, 0, 0)
        self.assertFalse(covers((-33.863, 151.208, -33.852, 151.2225), required))
        self.assertTrue(covers((-33.866, 151.208, -33.8485, 151.2275), required))
        self.assertTrue(covers(padded, required))
        self.assertFalse(covers(first, required))

    def test_download_rejects_partial_responses(self):
        bounds = (-34, 151, -33, 152)
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "region.osm"
            for partial in (
                b'<osm><remark>runtime error: timeout</remark><node id="1"/></osm>',
                b'<osm><node id="1"/><way id="2"><nd ref="9"/></way></osm>',
                b'<osm><node id="1"/><relation id="2"><member type="way" ref="9"/></relation></osm>',
            ):
                with patch("aerial_osm.urlopen", return_value=io.BytesIO(partial)):
                    with self.assertRaises(ValueError):
                        download_osm(target, bounds, "https://example.test/overpass")
                self.assertFalse(target.exists())
            valid = b'<osm version="0.6"><node id="1" lat="-33.5" lon="151.5"/></osm>'
            with patch("aerial_osm.urlopen", return_value=io.BytesIO(valid)):
                download_osm(target, bounds, "https://example.test/overpass")
            self.assertEqual(bounds, osm_bounds(target))


if __name__ == "__main__":
    unittest.main()
