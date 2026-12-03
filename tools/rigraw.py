#!/usr/bin/env python3
"""Sends one line to rigctld exactly as llog does and shows the raw answer.

For finding out how the installed rigctld and the radio react to a command:

    python3 tools/rigraw.py 'w TB;'
    python3 tools/rigraw.py 'w KY TEST;TB;'
    python3 tools/rigraw.py 'w KY E\\x04;TB;'      (\\x04 = end of the over)
    python3 tools/rigraw.py t

Options: --host 127.0.0.1  --port 4532  --wait 3 (seconds to wait for more)
"""
import argparse
import socket
import time


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("line", help=r"the line for rigctld; \xNN gives a byte")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=4532)
    ap.add_argument("--wait", type=float, default=3.0)
    args = ap.parse_args()
    line = args.line.encode("latin-1").decode("unicode_escape")
    print("sending:", repr(line))
    with socket.create_connection((args.host, args.port), timeout=5) as sock:
        started = time.time()
        sock.sendall((line + "\n").encode("latin-1"))
        sock.settimeout(args.wait)
        try:
            while True:
                data = sock.recv(4096)
                if not data:
                    print(f"{time.time() - started:6.2f} s  connection closed")
                    break
                print(f"{time.time() - started:6.2f} s  {data.decode('latin-1')!r}")
        except socket.timeout:
            print(f"{time.time() - started:6.2f} s  nothing more")


if __name__ == "__main__":
    main()
