"""Direct, unencrypted TUN between one private pair. Keep the source live throughout capture."""

import asyncio
import fcntl
import json
import os
import select
import socket
import stat
import struct
import subprocess
import threading
import time
import uuid
from pathlib import Path

role = Path("/role").read_text().strip()
control = role == "server"
server, worker = "198.18.7.1", "198.18.7.2"
local, remote = (server, worker) if control else (worker, server)
port = 17419
marker = str(uuid.uuid4())


def ip(*args):
    subprocess.run(["/usr/sbin/ip", *args], check=True)


def write(path, data):
    tmp = Path(path + ".new")
    tmp.write_text(json.dumps(data))
    tmp.replace(path)


if not Path("/dev/net/tun").exists():
    os.makedirs("/dev/net", exist_ok=True)
    os.mknod("/dev/net/tun", stat.S_IFCHR | 0o600, os.makedev(10, 200))
tun = os.open("/dev/net/tun", os.O_RDWR | os.O_NONBLOCK)
fcntl.ioctl(tun, 0x400454CA, struct.pack("16sH", b"uni0", 0x1001))
ip("addr", "add", local + "/30", "dev", "uni0")
ip("link", "set", "dev", "uni0", "mtu", "1300", "up")
ip("link", "set", "lo", "up")
config = Path("/link")
state = dict(marker=marker, tx=0, rx=0, bad=0, changes=0)


def allowed(pair, src, dst):
    # Only the stable node /30 and the isolated default K3s Pod CIDR.
    return pair == socket.inet_aton(src) + socket.inet_aton(dst) or (
        pair[:2] == pair[4:6] == bytes([10, 42]) and pair[2] != pair[6]
    )


def route():
    current = None
    link = None
    tick = 0
    while True:
        if time.monotonic() >= tick:
            tick = time.monotonic() + 0.05
            if config.exists():
                settings = json.loads(config.read_bytes())
                if settings != current:
                    if link:
                        link.close()
                    link = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                    link.bind((settings["ip"], port))
                    link.connect((settings["peer"], port))
                    link.setblocking(False)
                    label = bytes.fromhex(settings["label"])
                    state.update(changes=state["changes"] + 1, label=settings["label"])
                    current = settings
                    write("/netstat.json", state)
            write("/netstat.json", state)
        if not link:
            time.sleep(0.02)
            continue
        for fd in select.select([tun, link], [], [], 0.04)[0]:
            try:
                if fd == tun:
                    data = os.read(tun, 4096)
                    if data[0] >> 4 == 4 and allowed(data[12:20], local, remote):
                        link.send(label + data)
                        state["tx"] += 1
                else:
                    data = link.recv(4096)
                    if (
                        data[:16] == label
                        and len(data) > 35
                        and allowed(data[28:36], remote, local)
                    ):
                        os.write(tun, data[16:])
                        state["rx"] += 1
                    else:
                        state["bad"] += 1
            except (ConnectionRefusedError, BlockingIOError, ConnectionResetError):
                continue
            except OSError as e:
                if e.errno not in (99, 101, 113, 19):
                    raise


async def relay(reader, writer):
    """K3s listens on loopback. The dedicated server forwards only its stable control address."""
    if writer.get_extra_info("peername")[0] not in {worker, server}:
        writer.close()
        return

    async def pipe(r, w):
        while b := await r.read(65536):
            w.write(b)
            await w.drain()

    tasks = []
    upstream = None
    try:
        other, upstream = await asyncio.open_connection("127.0.0.1", 6443)
        tasks = [
            asyncio.create_task(pipe(reader, upstream)),
            asyncio.create_task(pipe(other, writer)),
        ]
        generation = state["changes"]
        while generation == state["changes"] and not any(t.done() for t in tasks):
            await asyncio.wait(tasks, timeout=0.2, return_when=asyncio.FIRST_COMPLETED)
    except OSError:
        pass
    finally:
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        if upstream:
            upstream.close()
        writer.close()


async def main():
    threading.Thread(target=route, daemon=True).start()
    if control:
        srv = await asyncio.start_server(relay, server, 6443)
    Path("/net-ready").touch()
    if control:
        await srv.serve_forever()
    else:
        await asyncio.Event().wait()


asyncio.run(main())
