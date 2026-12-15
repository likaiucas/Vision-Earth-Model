"""Offline checks for API configuration, requests and local task recovery."""
from io import BytesIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import aerial_generate as client


class GenerationConfigTests(unittest.TestCase):
    prefix = "https://service.invalid/tenant/v2"
    secret = "test-only"

    def test_requires_both_settings(self):
        for config in ({}, {"VEM_API_BASE_URL": self.prefix}, {"VEM_API_TOKEN": self.secret}):
            with self.subTest(keys=list(config)), patch.dict(os.environ, config, clear=True):
                with self.assertRaises(ValueError):
                    client.api_settings()

    def test_invalid_settings(self):
        for url in ("http://service.invalid", "https://", self.prefix+"?k=x",
                    "https://a@service.invalid", self.prefix+"#link", "https://service.invalid:bad",
                    "https://service.invalid/\r\nx", "https://[broken"):
            with patch.dict(os.environ, VEM_API_BASE_URL=url, VEM_API_TOKEN=self.secret):
                with self.assertRaises(ValueError) as err:
                    client.api_settings()
                self.assertNotIn(self.secret, str(err.exception))
        with patch.dict(os.environ, VEM_API_BASE_URL=self.prefix, VEM_API_TOKEN="Bearer abc"):
            with self.assertRaises(ValueError):
                client.api_settings()

    def test_custom_prefix_and_resume_without_resubmission(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(
            os.environ, VEM_API_BASE_URL=self.prefix+"/", VEM_API_TOKEN=self.secret
        ), patch.object(client, "build_opener") as opener, patch.object(client, "urlopen") as download:
            path = Path(folder)
            ref = path/"reference.mp4"
            ref.write_bytes(b"video")
            meta = dict(reference_sha256=client.sha256(ref), quality={"status":"pass"},
                        frame_count=120, fps=24, resolution=[640,360])
            (path/"capture.json").write_text(json.dumps(meta), encoding="utf8")
            send = opener.return_value.open
            send.side_effect = [BytesIO(b'{"task_id":"demo"}'), TimeoutError(),
                                BytesIO(b'{"status":"succeeded","video_url":"https://media.invalid/x"}')]
            download.return_value = BytesIO(b"0000ftypdemo")
            with patch("sys.argv", ["generate",folder,"--prompt","daylight"]):
                with self.assertRaises(TimeoutError):
                    client.main()
            with patch("sys.argv", ["generate",folder]):
                client.main()
            requests = [item.args[0] for item in send.call_args_list]
            self.assertEqual([r.get_method() for r in requests], ["POST","GET","GET"])
            self.assertEqual(requests[0].full_url, self.prefix+"/video_generation?sort=success_rate")
            for r in requests[1:]:
                self.assertEqual(r.full_url, self.prefix+"/query/video_generation/demo")
            for r in requests:
                self.assertEqual(r.get_header("Authorization"), "Bearer "+self.secret)
            download.assert_called_once_with("https://media.invalid/x", timeout=90)
            for record in path.glob("*.json"):
                data = record.read_text(encoding="utf8")
                self.assertNotIn(self.prefix, data)
                self.assertNotIn(self.secret, data)
            self.assertEqual((path/"realistic.mp4").read_bytes(), b"0000ftypdemo")


if __name__ == "__main__":
    unittest.main()
