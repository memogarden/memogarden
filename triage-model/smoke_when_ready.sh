#!/bin/bash
# wait for build_search_index to finish, then smoke-test the daemon
LOG=/home/kureshii/memogarden/triage-model/build-index.log
while ! grep -q "index written" "$LOG"; do sleep 60; done
echo "index ready $(date +%H:%M)"
cd /home/kureshii/memogarden/triage-model
HF_HOME=$PWD/hf-cache OMP_NUM_THREADS=3 .venv/bin/python -u embed_daemon.py > /tmp/embed-daemon-smoke.log 2>&1 &
DPID=$!
for i in $(seq 1 40); do [ -S ~/.local/share/memogarden/triage-model/embed.sock ] && break; sleep 2; done
sleep 2
.venv/bin/python - <<'PY'
import socket, json
from pathlib import Path
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(120)
s.connect(str(Path.home() / '.local/share/memogarden/triage-model/embed.sock'))
s.sendall(json.dumps({"op":"search","q":"Lazada invoice for my order","k":8}).encode())
buf = b""
while True:
    c = s.recv(65536)
    if not c: break
    buf += c
out = json.loads(buf)
print("SEMANTIC SMOKE RESULTS:")
for u, score in out["results"][:6]: print(f"  {score:.3f}  {u}")
PY
kill $DPID 2>/dev/null
echo "smoke done $(date +%H:%M)"
