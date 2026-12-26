#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${U_TMP:?}" "${U_ID:?}"
export COPYFILE_DISABLE=1
tar --no-xattrs -czf "$U_TMP/send.tgz" --exclude='__pycache__' *.mjs start.sh package*.json lab/Dockerfile $(find . -maxdepth 1 \( -name '*.py' -o -name '*.config.json' \) -print)
boxd machine cp --region fra "$U_TMP/send.tgz" "$U_ID:/tmp/xorath/send.tgz"
boxd machine exec "$U_ID" --region fra --timeout 180 -- bash -lc 'set -eu;cd /tmp/xorath;./inner "set -eu;cd lab;source ./env;mkdir -p busy;cd busy;tar xzf -;if test ! -d node_modules;then npm ci --ignore-scripts --no-fund --no-audit;fi" <send.tgz'
