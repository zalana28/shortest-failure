#!/usr/bin/env bash
# Install the extra guest payload on this lab, only for the Kubernetes probe.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${U_ID:?}"
boxd machine cp --region fra lab/kube.sh "$U_ID:/tmp/xorath/kube.sh"
boxd machine exec "$U_ID" --region fra --timeout 300 -- bash -lc '
set -euo pipefail
cd /tmp/xorath
./inner "cd lab && bash -s" <kube.sh
if test "$1" = k3s-node; then
    for image in busybox:1.37.0@sha256:5b0da975d434fb4475a57a353c505122dffbe8b066b7414a3a4391e20bc41028 rancher/mirrored-pause:3.6@sha256:74c4244427b7312c5b901fe0f67cbc53683d06f4f24c6faee65d4182bf0fa893; do
        docker pull "${image%:*:*}@sha256:${image##*:}" >/dev/null
        docker tag "${image%:*:*}@sha256:${image##*:}" "${image%@*}"
    done
    docker save busybox:1.37.0 rancher/mirrored-pause:3.6 | gzip -1 | ./inner "cd lab/kube && cat >apps.tar.gz"
fi' -- "${1:-k3s}"
