#!/usr/bin/env bash
# On the operator, use only a freshly created, dedicated Boxd machine.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
: "${U_ID:?set U_ID}" "${U_TMP:?set U_TMP}"
boxd machine get "$U_ID" --region fra --json >"$U_TMP/before-install.json"
python3 - "$U_TMP/before-install.json" <<'PY'
import os,sys,json,re
m=json.load(open(sys.argv[1]))
if m['id']!=os.environ['U_ID'] or not m.get('delete_after') or not m.get('ssh_disabled'):raise RuntimeError('expect TTL and SSH disabled')
if not re.fullmatch('xorath-universe-[a-z0-9]{6,16}',m['name']):raise RuntimeError('unrecognized lab name')
print(m['name'])
PY
remote_lab() {
 boxd machine exec "$U_ID" --region fra --timeout 900 -- bash -lc "set -eu; $1"
}
remote_lab 'test -c /dev/kvm;test ! -e /tmp/xorath;mkdir -m700 /tmp/xorath;docker version --format "{{.Server.Version}}"'
COPYFILE_DISABLE=1 tar -czf "$U_TMP/infra.tgz" -C "$PWD/lab" Dockerfile install.sh prepare.sh launch.sh
boxd machine cp --region fra "$U_TMP/infra.tgz" "$U_ID:/tmp/xorath/infra.tgz"
remote_lab 'cd /tmp/xorath;tar -xzf infra.tgz
( docker build --progress=plain --output type=local,dest=payload - < Dockerfile >docker.log 2>&1 ) & build=$!
bash launch.sh
echo "Nested kernel is ready"
bash prepare.sh
wait "$build"
echo "Guest image is ready"
tar -cf - install.sh -C payload tools.tgz | ./inner "cd lab;tar -xf -;cd ..;bash lab/install.sh"
'
