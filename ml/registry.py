"""Publish inert JSON predictions only. Never load serialized executable models."""

import hashlib
import json
from pathlib import Path

ROOT = Path("artifacts")


def put_blob(root, raw, extension=".json"):
    digest = hashlib.sha256(raw).hexdigest()
    (root / (digest + extension)).write_bytes(raw)
    return digest


def checked_blob(root, digest, extension=".json"):
    if (
        not isinstance(digest, str)
        or len(digest) != 64
        or any(x not in "0123456789abcdef" for x in digest)
    ):
        raise ValueError("Invalid digest")
    raw = (root / (digest + extension)).read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Artifact mismatch")
    return raw


def manifest_for(root):
    try:
        data = json.loads((root / "manifest.json").read_text())
        if (
            data["version"] == 1
            and isinstance(data["data"], str)
            and len(data["data"]) == 64
        ):
            checked_blob(root, data["sha256"])
            return data
    except (KeyError, ValueError, TypeError, OSError):
        return None


def save(report, scores, root=ROOT):
    root.mkdir(exist_ok=True, parents=True)
    encoded = json.dumps(scores, sort_keys=True, allow_nan=False).encode()
    digest = hashlib.sha256(encoded).hexdigest()
    (root / (digest + ".json")).write_bytes(encoded)
    (root / "metrics.json").write_text(json.dumps(report, indent=2, allow_nan=False))
    tmp = root / "manifest.tmp"
    tmp.write_text(
        json.dumps(
            dict(
                version=1,
                data=report["digest"],
                seed=report["seed"],
                sha256=digest,
                **report.get("native", {}),
            )
        )
    )
    tmp.replace(root / "manifest.json")


def score(symbol, asof=None, root=ROOT):
    try:
        manifest = json.loads((root / "manifest.json").read_text())
        digest = manifest["sha256"]
        if (
            manifest["version"] != 1
            or not all(c in "0123456789abcdef" for c in digest)
            or len(digest) != 64
        ):
            return None
        raw = (root / (digest + ".json")).read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            return None
        value = json.loads(raw)[symbol]
        if value["version"] != manifest["data"][:12] or (
            asof and asof != value["asOf"]
        ):
            return None
        return value
    except (ValueError, KeyError, TypeError, OSError):
        return None


if __name__ == "__main__":
    import sys

    print(json.dumps(score(sys.argv[1]), indent=2))
