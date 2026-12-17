# KubeBlocks 0.9.x / 1.0.x Addon Index

This `block-index` fork publishes an addon index built exclusively from the two
release branches of [`taylor840326/kubeblocks-addons`](https://github.com/taylor840326/kubeblocks-addons):

| Addon branch | Index constraint | Chart release |
| --- | --- | --- |
| `release-0.9` | `>=0.9.0, <1.0.0` | `https://github.com/taylor840326/kubeblocks-addons/releases/download/charts-0.9/<chart>-<version>.tgz` |
| `release-1.0` | `>=1.0.0, <1.1.0` | `https://github.com/taylor840326/kubeblocks-addons/releases/download/charts-1.0/<chart>-<version>.tgz` |

All upstream `addons/` entries that are not present in these two branches
(including charts requiring KubeBlocks `>=1.1.0` / `>=1.2.0`) are removed by the
generator. `applications/`, `cli-plugins/`, `krew-plugins/` are left untouched.

## Generate / validate locally

```bash
git init /tmp/kubeblocks-addons-fork
git -C /tmp/kubeblocks-addons-fork remote add origin https://github.com/taylor840326/kubeblocks-addons.git
git -C /tmp/kubeblocks-addons-fork fetch --depth=1 origin \
  refs/heads/release-0.9:refs/heads/release-0.9 \
  refs/heads/release-1.0:refs/heads/release-1.0
python3 scripts/build_index.py --repo /tmp/kubeblocks-addons-fork --root .
python3 scripts/validate_index.py
```

`build_index.py` rewrites `addons/<addon>/<version>.yaml` for every addon chart
in both branches, using `Chart.yaml` name, version, description and annotations
with fallbacks for missing metadata. It also writes
`.block-index-generated.json`, which lists managed files and channel metadata.

## Automation

`.github/workflows/sync-index.yml` runs:

- on a 15-minute schedule,
- on `workflow_dispatch`,
- on `repository_dispatch` event `addons-updated` (sent by the addons repo
  release workflow when the optional `INDEX_REPO_TOKEN` secret is configured),
- on pushes touching the generator scripts/workflow/documentation.

It fetches the two branches, regenerates and validates the index, and commits
the result to `main` using the workflow's `GITHUB_TOKEN` (`contents: write`).
Because `GITHUB_TOKEN` cannot trigger workflows in another repository, the
addons repository needs a fine-grained PAT (`INDEX_REPO_TOKEN`, contents write
on `taylor840326/block-index`) for immediate updates. Without it, the next
scheduled run picks up the new charts automatically.
