#!/usr/bin/env bash
set -eu
mkdir -p kube
cd kube
if test -s k3s && echo '267d18da7b3c837d82283f0588fb9031a8a6ff3c0dac772c260c40852ce515f6  k3s' | sha256sum -c -; then exit 0; fi
curl -fLsS --retry 2 'https://github.com/k3s-io/k3s/releases/download/v1.35.5+k3s1/k3s' -o k3s
echo '267d18da7b3c837d82283f0588fb9031a8a6ff3c0dac772c260c40852ce515f6  k3s'|sha256sum -c -
