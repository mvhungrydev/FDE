"""Sit between an MCP client and a stdio server and log every JSON-RPC message.

    python tools/spy.py wire.log -- python -m shipfast_mcp

Point a client at this command instead of the server, then read wire.log.
"""

import json
import subprocess
import sys
import threading

log_path, _, *server = sys.argv[1:]
log = open(log_path, "a", buffering=1)  # noqa: SIM115 - lives as long as the process
child = subprocess.Popen(server, stdin=subprocess.PIPE, stdout=subprocess.PIPE)


def pump(src, dst, arrow):
    for line in src:
        try:
            log.write(f"{arrow} {json.dumps(json.loads(line))}\n")
        except ValueError:
            log.write(f"{arrow} (not JSON) {line!r}\n")
        dst.write(line)
        dst.flush()
    dst.close()


threading.Thread(target=pump, args=(sys.stdin.buffer, child.stdin, "->"), daemon=True).start()
pump(child.stdout, sys.stdout.buffer, "<-")
sys.exit(child.wait())
