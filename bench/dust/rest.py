"""A firewall between the server and PostgreSQL forgets the connections that rested 50 seconds: it answers with a reset, or swallows.
rest.py PROGRAM "psql command": nobody may notice, neither after a quiet minute nor while others never pause. It takes 70 seconds, and wants
DATABASE_URL on 127.0.0.1:5432 without TLS. The database is emptied first."""
import http.client, os, select, signal, socket, struct, subprocess, sys, threading, time
PROGRAM, PSQL = sys.argv[1], sys.argv[2].split(); bad = 0; probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); probe.connect(("192.0.2.1", 9)); HERE = probe.getsockname()[0]
subprocess.run([*PSQL, "DROP SCHEMA public CASCADE; CREATE SCHEMA public"], check=True, capture_output=True)
def carry(a, b, mode):
    last = time.time(); dead = False
    while True:
        for x in select.select([a, b], [], [])[0]:
            try: data = x.recv(65536)
            except OSError: data = b""
            if not data: a.close(); b.close(); return
            dead = dead or time.time() - last > 50
            if dead and mode == "reset": a.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0)); a.close(); b.close(); return
            if not dead: last = time.time(); (b if x is a else a).sendall(data)
def firewall(l, mode):
    while True:
        a, _ = l.accept(); b = socket.create_connection(("127.0.0.1", 5432)); [s.setsockopt(6, 1, 1) for s in (a, b)]; threading.Thread(target=carry, args=(a, b, mode), daemon=True).start()
def ask(port, path, method="POST"):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    try: c.request(method, path); return c.getresponse().status
    except (OSError, http.client.HTTPException): return 0
    finally: c.close()
def trial(port, mode, lean, busy):
    global bad
    l = socket.create_server((HERE, port + 100)); threading.Thread(target=firewall, args=(l, mode), daemon=True).start()
    p = subprocess.Popen([PROGRAM], stderr=subprocess.DEVNULL, env={**os.environ, "SECRET": "s" * 40, "PORT": str(port), "LEAN": lean, "DATABASE_URL": f"postgres://postgres@{HERE}:{port + 100}/postgres?sslmode=disable"})
    for _ in range(200):
        if ask(port, "/up", "GET") == 200: break
        time.sleep(.05)
    end = time.time() + 66; others = []
    def crowd():
        while time.time() < end: others.append(ask(port, "/up", "GET")); time.sleep(.01)
    ts = [threading.Thread(target=ask, args=(port, "/tally")) for _ in range(6)] + ([threading.Thread(target=crowd) for _ in range(3)] if busy else []); [t.start() for t in ts]
    time.sleep(63); got = [ask(port, path) for path in ("/tally", "/token", "/tally", "/token", "/tally", "/tally")]; [t.join() for t in ts]; p.send_signal(signal.SIGTERM); p.wait(40)
    ok = got == [204, 200, 204, 200, 204, 204] and set(others) <= {200}; bad += not ok; print("ok   " if ok else "WRONG", mode, "lean", lean, "busy" if busy else "quiet", got, f"{len(others)} others, {len([x for x in others if x != 200])} failed", flush=True)
ts = [threading.Thread(target=trial, args=(8100 + i, m, l, b)) for i, (m, l, b) in enumerate((m, l, b) for m in ("reset", "swallow") for l in "01" for b in (0, 1))]
for t in ts: t.start(); time.sleep(.4)
[t.join() for t in ts]; sys.exit(bool(bad))
