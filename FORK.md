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

## Index inventory

The generated index contains 97 addon entries across 58 addon directories:
54 charts from `release-0.9` and 43 charts from `release-1.0`. The custom
`tikv` addon is published as `addons/tikv/0.9.0.yaml` and
`addons/tikv/1.0.0.yaml`.

Install an entry with:

```bash
kubectl apply -f https://raw.githubusercontent.com/taylor840326/block-index/main/addons/<addon>/<version>.yaml
```

## Using with kbcli

`kbcli addon index add` registers this repository as a Git addon index:

```bash
kbcli addon index add fork-index https://github.com/taylor840326/block-index.git
kbcli addon index update fork-index
kbcli addon search redis --index fork-index
kbcli addon search tikv --index fork-index
```

`kbcli addon install` additionally registers a cluster type by pulling
`<addon>-cluster-<version>` from a cluster chart repository. The two branches
of `taylor840326/kubeblocks-addons` publish cluster charts and `index.yaml` on
their rolling GitHub release tags, so pass the matching tag URL:

```bash
# KubeBlocks 1.0.x
kbcli addon install redis --index fork-index --version 1.0.4 \
  --cluster-chart-repo https://github.com/taylor840326/kubeblocks-addons/releases/download/charts-1.0
kbcli cluster create redis my-redis -n my-ns

kbcli addon install tikv --index fork-index --version 1.0.0 \
  --cluster-chart-repo https://github.com/taylor840326/kubeblocks-addons/releases/download/charts-1.0
kbcli cluster create tikv my-tikv -n my-ns

# KubeBlocks 0.9.x uses the charts-0.9 release tag and 0.9.x addon versions.
```

TiKV addon `1.0.0` supports `7.5.8` and `8.5.8`; cluster chart defaults are PD
`0.5C/1Gi/10Gi` and TiKV `1C/4Gi/10Gi`. See the addons repository `FORK.md`
for the full list of addon and cluster chart asset names and the hostNetwork
usage example.

## Acceptance snapshot (2026-12-17)

Environment: single-node OrbStack Kubernetes `v1.34.8+orb1` (arm64),
KubeBlocks `1.0.2`, Helm `3.18.4`.

Live deployment checks on the KubeBlocks 1.0.2 cluster:

| Addon | Version | Result |
| --- | --- | --- |
| Redis | 7.2.16 | Cluster `redis-addon-test` Running; authenticated `SET`/`GET` returned `OK`/`ok` |
| MySQL | 8.0.46 | Cluster `mysql-addon-test` Running; `SELECT version()` = 8.0.46; database/table create, insert and select succeeded |
| PostgreSQL | 16.15.0 | Cluster `postgresql-addon-test` Running; `psql SELECT version()` = PostgreSQL 16.15 |
| TiKV (PD+TiKV) | 7.5.8 | Cluster `tikv-test` Running; PD/TiKV services ready |
| TiKV (PD+TiKV) | 8.5.8 | Installed with `kbcli addon install tikv --index fork-index --version 1.0.0 --cluster-chart-repo .../charts-1.0`; Cluster `tikv-kbcli` Running (PD/TiKV 2/2, store state `Up`, version `8.5.8`) |
| JuiceFS metadata test | JuiceFS 1.3.1 | Volume `juicefs-test` on `tikv://tikv-test-pd.tikv-test.svc.cluster.local:2379/juicefs-test`; `juicefs status` OK; WebDAV NodePort 30081 returned HTTP 207 |
| JuiceFS metadata test on TiKV 8.5.8 | JuiceFS 1.3.1 | Volume `jfs858` on `tikv://tikv-kbcli-pd.addon-test.svc.cluster.local:2379/jfs858`; `juicefs format` and `juicefs status` succeeded |

The KubeBlocks 0.9.x branch was validated by the addons repository CI
(`helm lint`, `helm template` and rendered-YAML validation for changed charts),
local validation of `addons-cluster/tikv-cluster`, and local packaging of all
0.9.x addon charts and 48 cluster charts (published on the `charts-0.9` release
with `index.yaml`, including `tikv-cluster-0.9.0.tgz`). A live 0.9.x cluster was
not available in this single-node test environment.

### Test-environment note

In this OrbStack environment, the KubeBlocks 1.0.2 deployment defaulted to
`KUBEBLOCKS_ADDON_HELM_INSTALL_OPTIONS` containing
`--insecure-skip-tls-verify`. Helm 3.18.4 in the addon installer pod then
failed to fetch GitHub Release asset URLs (reported as `404 Not Found`) while
the same URL downloaded normally without that flag. Removing the flag from the
test deployment (`kubectl -n kb-system set env deploy/kubeblocks
KUBEBLOCKS_ADDON_HELM_INSTALL_OPTIONS='--atomic --cleanup-on-fail --wait'`)
fixed addon installation. This is an environment-specific workaround; no
KubeBlocks source or chart was modified.

The custom TiKV addon's ClusterDefinition is named `tikv`. Because KubeBlocks
uses the same name for the Addon, ClusterDefinition, and kubeblocks.io label
family, naming a test Cluster `tikv` (or creating a namespace/Cluster that
shadows the Addon reference) can make the Addon report
`Addon is used by some clusters` if an old Cluster references a
ClusterDefinition with that name. In normal kbcli usage the generated Cluster
name (`my-tikv`, `tikv-kbcli`, ...) is different from `tikv`; if you previously
created a Cluster named `tikv`, delete it before reinstalling the addon.
