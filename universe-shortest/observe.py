import json
import subprocess
import sys
import time
from pathlib import Path


def ctl(*args):
    return subprocess.check_output(
        ["/usr/local/bin/k3s", "kubectl", "--request-timeout=26s", *args],
        text=True,
        stderr=subprocess.DEVNULL,
        timeout=38,
    )


def ready():
    end = time.monotonic() + 155
    while time.monotonic() < end:
        try:
            nodes = json.loads(ctl("get", "nodes", "-o", "json"))["items"]
            rows = {
                n["metadata"]["name"]: dict(
                    uid=n["metadata"]["uid"],
                    ready=any(
                        x["type"] == "Ready" and x["status"] == "True"
                        for x in n["status"]["conditions"]
                    ),
                    ip=next(
                        x["address"]
                        for x in n["status"]["addresses"]
                        if x["type"] == "InternalIP"
                    ),
                )
                for n in nodes
            }
            if set(rows) == {"server", "worker"} and all(
                x["ready"] for x in rows.values()
            ):
                return rows
        except (StopIteration, KeyError, subprocess.SubprocessError):
            pass
        time.sleep(2)
    raise RuntimeError("both Kubernetes nodes did not report Ready")


if sys.argv[1] == "ready":
    print(json.dumps(ready()))


def deploy(revision):
    container = dict(
        name="checkout",
        image="docker.io/library/busybox:1.37.0",
        imagePullPolicy="Never",
        env=[
            dict(name="POD_IP", valueFrom=dict(fieldRef=dict(fieldPath="status.podIP")))
        ],
        command=[
            "sh",
            "-ec",
            "mkdir -p /www; echo "
            + revision
            + ' >/www/index.html;exec httpd -f -p "$POD_IP:8088" -h /www',
        ],
    )
    if revision == "v2":
        container["readinessProbe"] = {
            "exec": {"command": ["test", "-f", "/flags/release"]},
            "periodSeconds": 2,
            "timeoutSeconds": 3,
        }
        container["volumeMounts"] = [
            dict(name="gate", mountPath="/flags", readOnly=True)
        ]
    spec = dict(
        automountServiceAccountToken=False,
        nodeName="server",
        terminationGracePeriodSeconds=1,
        containers=[container],
    )
    if revision == "v2":
        spec["volumes"] = [
            dict(
                name="gate",
                hostPath=dict(path="/checkout-flags", type="DirectoryOrCreate"),
            )
        ]
    template = dict(
        metadata=dict(labels=dict(app="checkout", revision=revision)), spec=spec
    )
    dep = dict(
        apiVersion="apps/v1",
        kind="Deployment",
        metadata=dict(name="checkout"),
        spec=dict(
            replicas=1,
            selector=dict(matchLabels=dict(app="checkout")),
            strategy=dict(
                type="RollingUpdate", rollingUpdate=dict(maxSurge=1, maxUnavailable=0)
            ),
            template=template,
        ),
    )
    Path("/tmp/deploy.json").write_text(json.dumps(dep))
    ctl("apply", "-f", "/tmp/deploy.json")


def rollout(action):
    if action == "stage":
        deploy("v1")
        wait_state("v1")
        deploy("v2")
        return wait_state("mixed")
    if action == "undo":
        ctl("rollout", "undo", "deployment/checkout", "--to-revision=1")
        return wait_state("v1")
    if action == "continue":
        Path("/checkout-flags/release").touch()
        return wait_state("v2")
    if action == "mixed":
        return wait_state("mixed")
    raise ValueError(action)


def wait_state(target):
    deadline = time.monotonic() + 110
    inv = {}
    while time.monotonic() < deadline:
        try:
            items = json.loads(
                ctl(
                    "get",
                    "deployment,replicaset,pod",
                    "-o",
                    "json",
                )
            )["items"]
            live = [
                i
                for i in items
                if not i["metadata"].get("deletionTimestamp")
                and (
                    i["metadata"]["name"] == "checkout"
                    or i["metadata"].get("labels", {}).get("app") == "checkout"
                )
            ]
            rs = {
                i["metadata"]["labels"]["revision"]: i["metadata"]["uid"]
                for i in live
                if i["kind"] == "ReplicaSet" and i["spec"]["replicas"] > 0
            }
            pods = [i for i in live if i["kind"] == "Pod"]
            inv = {
                i["metadata"]["labels"]["revision"]: dict(
                    uid=i["metadata"]["uid"],
                    owner=i["metadata"]["ownerReferences"][0]["uid"],
                    ip=i["status"].get("podIP"),
                    ready=i["status"]
                    .get("containerStatuses", [{}])[0]
                    .get("ready", False),
                    phase=i["status"]["phase"],
                    node=i["spec"]["nodeName"],
                )
                for i in pods
            }
            expected = (
                {"v1": True, "v2": False} if target == "mixed" else {target: True}
            )
            if (
                len(pods) == len(expected)
                and {k: v["ready"] for k, v in inv.items()} == expected
                and set(rs) == set(inv)
                and all(
                    v["ip"] and v["phase"] == "Running" and v["owner"] == rs[k]
                    for k, v in inv.items()
                )
            ):
                d = next(i for i in live if i["kind"] == "Deployment")
                return dict(
                    uid=d["metadata"]["uid"],
                    generation=d["metadata"]["generation"],
                    desired=d["spec"]["template"]["metadata"]["labels"]["revision"],
                    rs=rs,
                    pods=inv,
                )
        except (subprocess.SubprocessError, IndexError, KeyError):
            pass
        time.sleep(1)
    raise RuntimeError("rollout " + target + " " + str(inv))


def wire():
    return json.loads(Path("/netstat.json").read_bytes())


if sys.argv[1] in ("rollout", "wire"):
    print(json.dumps(globals()[sys.argv[1]](*sys.argv[2:])))

if sys.argv[1] == "install":
    script = """
    while :; do
      if [ -s /exchange/target ] && [ ! -s /exchange/response ];then
        read host label </exchange/target
        if v=$(wget -T 3 -qO - "http://$host:8088/?trial=$label");then
          echo "$host $label $v" >/exchange/tmp
          mv /exchange/tmp /exchange/response
        fi
      fi
      sleep 0.3
    done
    """
    spec = dict(
        apiVersion="v1",
        kind="Pod",
        metadata=dict(name="reader"),
        spec=dict(
            nodeName="worker",
            hostNetwork=False,
            automountServiceAccountToken=False,
            containers=[
                dict(
                    name="reader",
                    image="docker.io/library/busybox:1.37.0",
                    imagePullPolicy="Never",
                    command=["sh", "-c", script],
                    volumeMounts=[dict(name="io", mountPath="/exchange")],
                )
            ],
            volumes=[
                dict(
                    name="io", hostPath=dict(path="/readback", type="DirectoryOrCreate")
                )
            ],
        ),
    )
    Path("/tmp/reader.json").write_text(json.dumps(spec))
    ctl("create", "-f", "/tmp/reader.json")
    ctl("wait", "--timeout=25s", "--for=condition=Ready", "pod/reader")
    pod = json.loads(ctl("get", "pod", "reader", "-o", "json"))
    print(
        json.dumps(
            dict(
                uid=pod["metadata"]["uid"],
                node=pod["spec"]["nodeName"],
                container=pod["status"]["containerStatuses"][0]["containerID"],
                command=pod["spec"]["containers"][0]["command"],
            )
        )
    )
if sys.argv[1] == "fetch":
    import ipaddress, re

    host, label = sys.argv[2:4]
    if ipaddress.ip_address(host) not in ipaddress.ip_network(
        "10.42.0.0/16"
    ) or not re.fullmatch("[a-f0-9]{32}", label):
        raise ValueError("unexpected destination")
    tmp = Path("/readback/" + label)
    tmp.write_text(host + " " + label + "\n")
    tmp.replace("/readback/target")
    response = Path("/readback/response")
    for _ in range(240):
        if response.exists():
            actual, nonce, rev = response.read_text().split()
            if (actual, nonce) != (host, label):
                raise ValueError("wrong readback")
            print(
                json.dumps(
                    dict(
                        ip=actual,
                        trial=nonce,
                        nonce=rev,
                        role=Path("/role").read_text().strip(),
                    )
                )
            )
            break
        time.sleep(0.25)
    else:
        raise RuntimeError("no worker Pod response")
