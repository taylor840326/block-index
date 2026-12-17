#!/usr/bin/env python3
"""Validate the generated KubeBlocks 0.9.x / 1.0.x addon index."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(".").resolve()
MANIFEST = ROOT / ".block-index-generated.json"
EXPECTED = {
    "0.9": ">=0.9.0, <1.0.0",
    "1.0": ">=1.0.0, <1.1.0",
}
URL_PREFIX = (
    "https://github.com/taylor840326/kubeblocks-addons/releases/download/charts-"
)


def main() -> int:
    if not MANIFEST.is_file():
        print("missing .block-index-generated.json", file=sys.stderr)
        return 1
    manifest = json.loads(MANIFEST.read_text())
    files = manifest.get("files", [])
    if len(files) == 0:
        print("manifest lists no generated files", file=sys.stderr)
        return 1

    listed = set(files)
    on_disk = {
        p.relative_to(ROOT).as_posix()
        for p in (ROOT / "addons").glob("*/*.y*ml")
        if p.is_file()
    }
    extra = sorted(on_disk - listed)
    missing = sorted(listed - on_disk)
    if extra:
        print(f"unmanaged addon files present: {extra[:10]}", file=sys.stderr)
        return 1
    if missing:
        print(f"manifest entries missing on disk: {missing[:10]}", file=sys.stderr)
        return 1

    counts: Counter[str] = Counter()
    addons = set()
    for rel in sorted(listed):
        doc = yaml.safe_load((ROOT / rel).read_text()) or {}
        assert doc.get("kind") == "Addon", f"{rel}: not an Addon"
        assert doc.get("apiVersion") == "extensions.kubeblocks.io/v1alpha1", rel
        meta = doc.get("metadata") or {}
        name = meta.get("name")
        labels = meta.get("labels") or {}
        annotations = meta.get("annotations") or {}
        version = str(labels.get("addon.kubeblocks.io/version") or "")
        constraint = annotations.get("addon.kubeblocks.io/kubeblocks-version")
        channel = None
        if constraint == EXPECTED["0.9"]:
            channel = "0.9"
        elif constraint == EXPECTED["1.0"]:
            channel = "1.0"
        else:
            raise AssertionError(f"{rel}: unexpected kubeblocks-version {constraint!r}")
        assert rel == f"addons/{name}/{version}.yaml", f"{rel}: path/name/version mismatch"
        assert labels.get("addon.kubeblocks.io/model"), f"{rel}: missing model label"
        assert labels.get("addon.kubeblocks.io/provider"), f"{rel}: missing provider label"
        url = (doc.get("spec") or {}).get("helm", {}).get("chartLocationURL", "")
        prefix = f"{URL_PREFIX}{channel}/"
        assert url.startswith(prefix), f"{rel}: unexpected chartLocationURL {url}"
        assert url.endswith(f"/{name}-{version}.tgz"), f"{rel}: unexpected asset name {url}"
        installable = (doc.get("spec") or {}).get("installable") or {}
        assert installable.get("autoInstall") is True, f"{rel}: autoInstall not true"
        counts[channel] += 1
        addons.add(name)

    assert counts["0.9"] > 0 and counts["1.0"] > 0, "empty channel"
    print(
        f"Index validation passed: {len(listed)} entries, {len(addons)} addons, "
        f"per channel {dict(counts)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
