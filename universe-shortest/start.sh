#!/bin/sh
set -eu
while [ ! -e /staged ]; do sleep .1; done
exec >/tmp/boot 2>&1
mkdir -p /sys/fs/cgroup /run /etc/rancher/k3s
grep -q " /sys/fs/cgroup cgroup2" /proc/mounts || mount -t cgroup2 none /sys/fs/cgroup
python3 -Bu /bridge.py >/tmp/bridge 2>&1 &
while [ ! -e /net-ready ];do sleep .1;done
role=$(cat /role)
export K3S_TOKEN=$(cat /join)
if [ "$role" = server ];then
 addr=198.18.7.1
 set -- server --bind-address 127.0.0.1 --advertise-address "$addr" --tls-san "$addr" --flannel-backend host-gw --disable traefik,servicelb,metrics-server,coredns,local-storage --disable-network-policy --disable-cloud-controller --disable-helm-controller --egress-selector-mode disabled --write-kubeconfig-mode 600 --disable-kube-proxy
else
 addr=198.18.7.2
 set -- agent --server https://198.18.7.1:6443 --bind-address 127.0.0.1
fi
/usr/local/bin/k3s "$@" --flannel-iface=uni0 --node-name "$role" --node-ip "$addr" --snapshotter native --prefer-bundled-bin --kubelet-arg=address=127.0.0.1 --kubelet-arg=healthz-bind-address=127.0.0.1 --kubelet-arg=cgroup-driver=cgroupfs --kubelet-arg=fail-swap-on=false --kubelet-arg=cgroups-per-qos=false --kubelet-arg=enforce-node-allocatable= --kubelet-arg=protect-kernel-defaults=false --resolv-conf=/etc/resolv.conf >/tmp/kube.log 2>&1 &
echo $! >/tmp/pid
if [ "$role" = worker ];then
 python3 -Bu /service.py client >/tmp/client.log 2>&1 &
fi
wait
