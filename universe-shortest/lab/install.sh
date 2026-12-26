set -eu
cd lab
echo "docker.io/library/postgres@sha256:13549a9e842d6c688c77087e518976f54fa998fb961eeb642e9f86ff0af27caa" >image.name
cp cluster.toml original.toml
sed -i 's/192.0.2.10/10.0.2.15/g;s/"eth0"/"ens3"/;s/64GiB/34GiB/;s/"latest"/"0.1.16"/;s/"1.1.1.1", "8.8.8.8"/"10.0.2.3"/' cluster.toml
./virtax-install up cluster.toml --dry-run >dry.log 2>&1
./virtax-install up cluster.toml >up.log 2>&1
set -e
umask 077
curl -fsSLO https://storage.googleapis.com/virtax-releases/releases/0.1.16/vx-linux-x86_64.tar.gz
echo "92963e25355ef62ff145fd5f5410e37eb701dd61d85831b68660fced2aec7261  vx-linux-x86_64.tar.gz"|sha256sum -c -
tar xzf vx-linux-x86_64.tar.gz
cat >env <<'END'
export PATH="$HOME/tools/bin:/usr/lib/postgresql/18/bin:$PATH"
export VIRTAX_API=10.0.2.15 VIRTAX_API_KEY="$(cat "$HOME/lab/.virtax-state/api-key")"
export UNIVERSE_IMAGE="$(cat "$HOME/lab/image.name")"
export UNIVERSE_LAB=isolated
END
source ./env
./vx node list
./vx machine list
