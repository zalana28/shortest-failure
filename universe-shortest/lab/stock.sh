#!/usr/bin/env bash
# On the disposable host, independently reinstall packaged tools without the guest agent.
set -euo pipefail
docker run --rm --entrypoint /bin/sh docker.io/library/postgres@sha256:13549a9e842d6c688c77087e518976f54fa998fb961eeb642e9f86ff0af27caa -ec '
sha256sum /usr/lib/postgresql/16/bin/postgres /usr/lib/postgresql/16/bin/pgbench
/usr/lib/postgresql/16/bin/pgbench --version
apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends redis-server redis-tools >/dev/null
sha256sum /usr/bin/redis-server /usr/bin/redis-cli "$(readlink -f /usr/bin/redis-server)"
dpkg-query -W postgresql-16 postgresql-client-16 redis-server redis-tools
'
