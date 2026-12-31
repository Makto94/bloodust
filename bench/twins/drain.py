"""A stop while PostgreSQL still owes the answer to a request in chunks with more bytes behind it.
drain.py "psql command" PID: the answer must come, and the server must leave by itself with status 0 (the caller looks)."""
import os, signal, socket, subprocess, sys, time
PSQL, PID = sys.argv[1].split(), int(sys.argv[2])
hold = subprocess.Popen([*PSQL[:-1]], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
hold.stdin.write("begin; lock table twin_written; select 'held';\n"); hold.stdin.flush()
while "held" not in hold.stdout.readline(): pass
clients = []
for tail in (0, 1, 60, 200, 5000):
    s = socket.create_connection(("127.0.0.1", 8080)); s.settimeout(8)
    s.sendall(b"POST /write/%d HTTP/1.1\r\nHost: a\r\nTransfer-Encoding: chunked\r\n\r\n2\r\nhi\r\n0\r\n\r\n" % (tail + 1) + (b"GET /hello/x HTTP/1.1\r\nHost: a\r\n\r\n" * 200)[:tail])
    clients.append((tail, s))
time.sleep(0.5); os.kill(PID, signal.SIGTERM); time.sleep(0.3)
hold.stdin.write("commit;\n"); hold.stdin.close(); bad = 0
for tail, s in clients:
    got = b""
    try:
        while part := s.recv(65536): got += part
    except OSError as e: got += b" " + str(e).encode()
    if not got.startswith(b"HTTP/1.1 201"): bad += 1; print("WRONG", tail, got[:60])
print("drain: wrong", bad); sys.exit(bool(bad))
