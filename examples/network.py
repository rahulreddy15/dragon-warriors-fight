"""Force this onto a different node from echo with --pool testpeer."""
import os
from urllib.request import urlopen

url = "http://echo.maclab.svc.cluster.local:8080"
client = os.environ["NODE_NAME"]
with urlopen(url + "/", timeout=10) as reply:
    server = reply.read().decode().strip()
with urlopen(url + "/data", timeout=10) as reply:
    payload = reply.read()
if payload != b"x" * 262144:
    raise RuntimeError("Unexpected payload")
print(f"{client} -> {server}: DNS and 256 KiB OK")
if client == server:
    raise RuntimeError("Same-node result only. Select a peer on another node.")
