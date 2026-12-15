"""Submit or resume one video task using a user-configured H3 endpoint for a validated aerial capture."""

import argparse
import base64
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen

from aerial_render import sha256


def api_settings():
    """Read a provider-specific API prefix and bearer token from the local process."""
    base = os.environ.get("VEM_API_BASE_URL", "").strip()
    token = os.environ.get("VEM_API_TOKEN", "").strip()
    if not base or not token:
        raise ValueError("Set VEM_API_BASE_URL and VEM_API_TOKEN in your local environment.")
    try:
        parsed = urlsplit(base)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
                or parsed.port == 0 or any(c in base for c in "?#\\\\")
                or any(ord(c) <= 32 or ord(c) == 127 for c in base)):
            raise ValueError
    except ValueError:
        raise ValueError("VEM_API_BASE_URL must be an HTTPS API prefix without credentials, query or fragment.") from None
    if not token.isascii() or not token.isprintable() or " " in token:
        raise ValueError("VEM_API_TOKEN must be the token alone, without a Bearer prefix.")
    return base.rstrip("/"), token


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def save_json(path, value):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8") as file:
        staged = Path(file.name)
        json.dump(value, file, indent=2)
    try:
        staged.replace(path)
    finally:
        staged.unlink(missing_ok=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("capture", type=Path)
    cli.add_argument("--prompt")
    cli.add_argument("--reference-image", type=Path, action="append", default=[])
    cli.add_argument("--ratio", default="adaptive",
                     choices=("adaptive", "21:9", "16:9", "4:3", "1:1", "3:4", "9:16"))
    cli.add_argument("--verified-task-id", help="only for a task already verified against this exact input")
    cli.add_argument("--accept-degraded", action="store_true", help="submit despite recorded geometry errors")
    args = cli.parse_args()
    capture = args.capture
    manifest = json.loads((capture / "capture.json").read_text(encoding="utf-8"))
    reference = capture / "reference.mp4"
    fingerprint = sha256(reference)
    if fingerprint != manifest["reference_sha256"]:
        cli.error("Reference video does not match the capture manifest")
    try:
        api, token = api_settings()
    except ValueError as error:
        cli.error(str(error))

    def request(path, payload=None):
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        with build_opener(NoRedirect()).open(Request(api + path, data=data, headers=headers), timeout=240) as reply:
            return json.load(reply)

    receipt = capture / "generation.json"
    response = capture / "generation-submit-response.json"
    if not receipt.exists():
        if args.verified_task_id:
            cli.error("Recovery requires an existing local submission receipt")
        if not args.prompt:
            cli.error("Supply --prompt for the initial submission")
        if manifest["quality"]["status"] != "pass" and not args.accept_degraded:
            cli.error("Inspect render.log before submitting this degraded reference")
        duration = manifest["frame_count"] / manifest["fps"]
        if (duration != int(duration) or not 4 <= duration <= 15 or reference.stat().st_size > 45_000_000
                or manifest["fps"] not in range(24, 61) or min(manifest["resolution"]) < 256):
            cli.error("H3 requires a supported resolution, 24–60 fps, 4–15 whole seconds and an inline-sized clip")
        if len(args.reference_image) > 9:
            cli.error("H3 accepts up to nine reference images")
        images = []
        media = [{"type": "video_url", "role": "reference_video", "video_url": {
            "url": "data:video/mp4;base64," + base64.b64encode(reference.read_bytes()).decode("ascii")}}]
        for path in args.reference_image:
            data = path.read_bytes()
            if data.startswith(b"\xff\xd8\xff"):
                mime = "image/jpeg"
            elif data.startswith(b"\x89PNG\r\n\x1a\n"):
                mime = "image/png"
            else:
                cli.error(f"Expected a JPEG or PNG reference image: {path}")
            images.append({"filename": path.name, "sha256": sha256(path)})
            media.append({"type": "image_url", "role": "reference_image", "image_url": {
                "url": f"data:{mime};base64," + base64.b64encode(data).decode("ascii")}})
        payload = {
            "model": "MiniMax-H3", "duration": int(duration), "resolution": "768P", "ratio": args.ratio,
            "aigc_watermark": False, "content": [{"type": "text", "text": args.prompt}, *media],
        }
        if len(json.dumps(payload).encode("utf-8")) > 64 * 1024 * 1024:
            cli.error("H3 request exceeds 64 MiB")
        state = {"reference_sha256": fingerprint, "reference_images": images,
                 "state": "submitting", "prompt": args.prompt, "ratio": args.ratio}
        with receipt.open("x", encoding="utf-8") as stream:
            json.dump(state, stream)
        try:
            result = request("/video_generation?sort=success_rate", payload)
        except HTTPError as error:
            if error.code >= 500:
                raise
            try:
                rejection = json.load(error)
            except ValueError:
                rejection = {}
            save_json(response, rejection)
            state.update(state="rejected", http_status=error.code)
            save_json(receipt, state)
            message = (rejection.get("base_resp") or {}).get("status_msg", error.reason)
            raise SystemExit(f"H3 rejected the submission (HTTP {error.code}): {message}")
        save_json(response, result)

    state = json.loads(receipt.read_text(encoding="utf-8"))
    if state["reference_sha256"] != fingerprint:
        cli.error("Submission receipt belongs to a different input")
    output = capture / "realistic.mp4"
    if state["state"] == "complete" and output.is_file():
        print(output)
        return
    if not state.get("task_id"):
        result = json.loads(response.read_text(encoding="utf-8")) if response.exists() else {}
        state["task_id"] = result.get("task_id") or result.get("task", {}).get("id") or args.verified_task_id
    task_id = state["task_id"]
    if not task_id or not re.fullmatch(r"[A-Za-z0-9_-]+", str(task_id)):
        cli.error("Submission remains ambiguous. Verify its task ID before resuming; no duplicate POST was sent.")
    state["state"] = "polling"
    save_json(receipt, state)
    for _ in range(120):
        result = request("/query/video_generation/" + str(task_id))
        save_json(capture / "generation-query-response.json", result)
        task = result.get("task", result)
        status = str(task.get("status", "")).lower()
        print(task_id, status, flush=True)
        if status in {"failed", "fail", "cancelled", "canceled", "expired", "error"}:
            state["state"] = status
            save_json(receipt, state)
            raise SystemExit(f"Task ended: {status}")
        if status in {"succeeded", "success"}:
            url = (task.get("content") or {}).get("url") or task.get("video_url")
            if not isinstance(url, str) or not url.startswith("https://"):
                raise SystemExit("Task returned no HTTPS video URL")
            part = output.with_suffix(".part")
            with urlopen(url, timeout=90) as source, part.open("wb") as target:
                shutil.copyfileobj(source, target)
            with part.open("rb") as stream:
                if stream.read(12)[4:8] != b"ftyp":
                    raise SystemExit("Downloaded file is not an MP4")
            part.replace(output)
            state["state"] = "complete"
            save_json(receipt, state)
            return
        time.sleep(15)
    raise SystemExit("Polling window ended; rerun to resume the same task")


if __name__ == "__main__":
    main()
