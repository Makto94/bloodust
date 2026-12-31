"""One request in chunks, good or malformed, with more bytes behind it: the server must answer and stay up.  tail.py [PORT]"""
import socket, sys, time
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8080; bad = 0

def talk(data):
    with socket.create_connection(("127.0.0.1", PORT), 5) as s:
        s.settimeout(0.3); s.sendall(data); got = b""
        try:
            while part := s.recv(65536): got += part
        except (ConnectionResetError, TimeoutError): pass
    return got

for path in (b"/store", b"/body", b"/none", b"/hello/%zz", b"/hello/a%2fb", b"/no%2fne", b"/hello/x#y", b"*"):
    for version in (b"1.1", b"1.0"):
        for close in (b"Connection: close\r\n", b""):
            for tail in (0, 200, 5000):
                got = talk(b"POST %s HTTP/%s\r\nHost: a\r\n%sTransfer-Encoding: chunked\r\n\r\n2\r\nhi\r\n0\r\n\r\n" % (path, version, close) + b"GET /hello/x HTTP/1.1\r\nHost: a\r\nConnection: close\r\n\r\n" * (tail // 50) + b"G" * (tail % 50))
                time.sleep(0.02)
                try: alive = talk(b"GET /hello/up HTTP/1.1\r\nHost: a\r\nConnection: close\r\n\r\n").startswith(b"HTTP/1.1 200")
                except OSError: alive = False
                if not got.startswith(b"HTTP/1.1 ") or not alive:
                    bad += 1; print("WRONG", path, version, close, tail, got[:40], "alive" if alive else "THE SERVER IS GONE")
                    if not alive: sys.exit(1)
print("tail: wrong", bad); sys.exit(bool(bad))
