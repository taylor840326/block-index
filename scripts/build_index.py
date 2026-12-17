#!/usr/bin/env python3
"""Build KubeBlocks 0.9.x / 1.0.x addon index entries from the addons fork.

Reads addons/*/Chart.yaml from both release-0.9 and release-1.0 branches of
taylor840326/kubeblocks-addons and writes extensions.kubeblocks.io/v1alpha1
Addon manifests into addons/<addon>/<version>.yaml.

Chart tarballs are published as GitHub release assets by the addons fork:

  https://github.com/<owner>/<addons-repo>/releases/download/charts-<channel>/<chart>-<version>.tgz

All generated entries use a normalized KubeBlocks compatibility range:
  channel 0.9 -> >=0.9.0, <1.0.0
  channel 1.0 -> >=1.0.0, <1.1.0
"""

from __future__ import annotations

import argparse
import io
import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

import yaml

CHANNELS = [
    {
        "channel": "0.9",
        "ref": "release-0.9",
        "constraint": ">=0.9.0, <1.0.0",
        "release_tag": "charts-0.9",
    },
    {
        "channel": "1.0",
        "ref": "release-1.0",
        "constraint": ">=1.0.0, <1.1.0",
        "release_tag": "charts-1.0",
    },
]

# Upstream charts that omit addon.kubeblocks.io/model or provider metadata.
MODEL_FALLBACK = {
    "dmdb": "RDBMS",
    "flink": "streaming",
    "hadoop-hdfs": "big-data",
    "hbase": "wide-column",
    "hive": "data-warehouse",
    "spark": "compute",
    "influxdb": "time-series",
}
PROVIDER_FALLBACK = "community"
MANIFEST_NAME = ".block-index-generated.json"


def run_git(repo: str, *args: str, binary: bool = False):
    proc = subprocess.run(
        ["git", "-C", repo, *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"git {' '.join(args)} failed: {proc.stderr.decode('utf-8', 'replace').strip()}"
        )
    return proc.stdout if binary else proc.stdout.decode("utf-8")


def iter_charts(repo: str, ref: str) -> Iterable[Tuple[str, dict]]:
    data = run_git(repo, "archive", "--format=tar", ref, "addons", binary=True)
    with tarfile.open(fileobj=io.BytesIO(data)) as tf:
        for member in tf.getmembers():
            if not member.isfile():
                continue
            parts = member.name.split("/")
            if len(parts) != 3 or parts[0] != "addons" or parts[2] != "Chart.yaml":
                continue
            addon_dir = parts[1]
            f = tf.extractfile(member)
            if f is None:
                continue
            chart = yaml.safe_load(f.read()) or {}
            yield addon_dir, chart


def build_entry(
    addon: str,
    chart: dict,
    channel_cfg: dict,
    owner: str,
    addons_repo: str,
) -> Tuple[str, dict]:
    name = str(chart.get("name") or addon)
    version = str(chart.get("version") or "")
    if not name or not version:
        raise ValueError(f"{addon}: Chart.yaml missing name or version")
    if name != addon:
        raise ValueError(f"{addon}: Chart name {name!r} does not match directory")

    annotations = chart.get("annotations") or {}
    model = annotations.get("addon.kubeblocks.io/model") or MODEL_FALLBACK.get(
        name, "other"
    )
    provider = annotations.get("addon.kubeblocks.io/provider") or PROVIDER_FALLBACK
    description = chart.get("description") or f"{name} addon for KubeBlocks"
    channel = channel_cfg["channel"]
    filename = f"{name}-{version}.tgz"
    chart_url = (
        f"https://github.com/{owner}/{addons_repo}/releases/download/"
        f"{channel_cfg['release_tag']}/{filename}"
    )

    doc = {
        "apiVersion": "extensions.kubeblocks.io/v1alpha1",
        "kind": "Addon",
        "metadata": {
            "annotations": {
                "addon.kubeblocks.io/kubeblocks-version": channel_cfg["constraint"],
            },
            "labels": {
                "addon.kubeblocks.io/model": str(model),
                "addon.kubeblocks.io/provider": str(provider),
                "addon.kubeblocks.io/name": name,
                "addon.kubeblocks.io/version": version,
            },
            "name": name,
        },
        "spec": {
            "defaultInstallValues": [{"enabled": True}],
            "description": description,
            "helm": {"chartLocationURL": chart_url},
            "installable": {"autoInstall": True},
            "type": "Helm",
        },
    }
    rel_path = f"addons/{name}/{version}.yaml"
    return rel_path, doc


def dump_doc(doc: dict) -> str:
    return yaml.safe_dump(
        doc,
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
        width=100,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repo",
        required=True,
        help="Path to a clone of the addons fork containing release-0.9 and release-1.0 refs",
    )
    parser.add_argument(
        "--root",
        default=".",
        help="Block-index repository root (default: current directory)",
    )
    parser.add_argument("--owner", default="taylor840326")
    parser.add_argument("--addons-repo", default="kubeblocks-addons")
    parser.add_argument(
        "--keep-unmanaged",
        action="store_true",
        help="Keep existing addon YAML entries that are not generated from the fork branches",
    )
    args = parser.parse_args()

    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"root not found: {root}", file=sys.stderr)
        return 1

    generated: Dict[str, dict] = {}
    per_channel: Dict[str, int] = {}
    for cfg in CHANNELS:
        try:
            charts = list(iter_charts(args.repo, cfg["ref"]))
        except RuntimeError as exc:
            print(f"failed to read ref {cfg['ref']}: {exc}", file=sys.stderr)
            return 1
        count = 0
        for addon, chart in charts:
            if chart.get("type") == "library" or addon == "kblib" or addon == "common":
                continue
            rel_path, doc = build_entry(
                addon, chart, cfg, args.owner, args.addons_repo
            )
            if rel_path in generated:
                print(f"duplicate generated entry: {rel_path}", file=sys.stderr)
                return 1
            generated[rel_path] = doc
            count += 1
        per_channel[cfg["channel"]] = count
        print(f"channel {cfg['channel']} ({cfg['ref']}): {count} addon chart(s)")

    # Remove entries generated by a previous run that no longer exist.
    manifest_path = root / MANIFEST_NAME
    previous: List[str] = []
    if manifest_path.exists():
        try:
            previous = json.loads(manifest_path.read_text()).get("files", [])
        except Exception:
            previous = []

    removed = 0
    for rel in previous:
        if rel in generated:
            continue
        target = (root / rel).resolve()
        try:
            target.relative_to(root)
        except ValueError:
            continue
        if target.is_file():
            target.unlink()
            removed += 1
            print(f"removed stale generated entry: {rel}")

    written = 0
    for rel_path in sorted(generated):
        target = root / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        content = dump_doc(generated[rel_path])
        if not target.exists() or target.read_text() != content:
            target.write_text(content)
            written += 1

    # The addon index is fully managed from the fork's release branches: drop
    # upstream entries that are not present in those branches (e.g. >=1.1
    # charts or historical chart versions that the fork does not build).
    pruned = 0
    if not args.keep_unmanaged:
        addons_dir = root / "addons"
        if addons_dir.is_dir():
            for target in sorted(addons_dir.glob("*/*.y*ml")):
                rel = target.relative_to(root).as_posix()
                if rel in generated:
                    continue
                if target.is_file():
                    target.unlink()
                    pruned += 1
            for directory in sorted(
                (p for p in addons_dir.iterdir() if p.is_dir()),
                key=lambda p: len(p.parts),
                reverse=True,
            ):
                try:
                    directory.rmdir()
                except OSError:
                    pass

    manifest_path.write_text(
        json.dumps(
            {
                "generated_by": "scripts/build_index.py",
                "owner": args.owner,
                "addons_repo": args.addons_repo,
                "channels": {
                    cfg["channel"]: {
                        "ref": cfg["ref"],
                        "constraint": cfg["constraint"],
                        "release_tag": cfg["release_tag"],
                    }
                    for cfg in CHANNELS
                },
                "files": sorted(generated),
            },
            indent=2,
            sort_keys=False,
        )
        + "\n"
    )

    print(
        f"total generated entries: {len(generated)}, written: {written}, removed: {removed} "
        f"(per channel: {per_channel})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
