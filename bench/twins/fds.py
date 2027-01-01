"""Is a socket ever left open?  fds.py PROGRAM  (its environment goes to the program; Linux)
Clients that leave at every point, and more than `max_conns` at once. Then the open files of the process are counted."""
import os, socket, struct, subprocess, sys, threading, time
bad = 0
def trial(lean, most):
    global bad
    log = open("fds.err", "w+"); p = subprocess.Popen([sys.argv[1]], stderr=log, env={**os.environ, "LEAN": lean, "MAX_CONNS": str(most)}); answers = [0, 0]
    def client(how):
        try:
            with socket.create_connection(("127.0.0.1", 8080), 5) as s:
                if how == 1: s.sendall(b"GET /hello/a HT")
                if how == 2: s.sendall(b"GET /ask/hi HTTP/1.1\r\nHost: a\r\n\r\n")
                if how == 3: s.sendall(b"GET /ask/hi HTTP/1.1\r\nHost: a\r\nConnection: close\r\n\r\n"); answers[s.recv(64).startswith(b"HTTP/1.1 200")] += 1
                if how == 4: s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        except OSError: pass
    def many(k):
        for i in range(1200): client((i + k) % 5)
    for _ in range(100):
        client(3)
        if answers[1] > 10: break
        time.sleep(.05)
    opened = lambda: len(os.listdir(f"/proc/{p.pid}/fd")); time.sleep(1); before = opened()
    crowd = []
    for _ in range(300):
        try: crowd.append(socket.create_connection(("127.0.0.1", 8080), 5))
        except OSError: pass
    ts = [threading.Thread(target=many, args=(k,)) for k in range(6)]; [t.start() for t in ts]; [t.join() for t in ts]; [s.close() for s in crowd]
    end = time.time() + 15
    while opened() > before and time.time() < end: time.sleep(.2)
    after = opened(); answers[1] = 0; client(3); p.terminate(); code = p.wait(30); log.seek(0); fell_back = lean == "1" and "no io_uring" in log.read()
    ok = after <= before and answers[1] == 1 and code == 0 and not fell_back; bad += not ok
    print("ok   " if ok else "WRONG", "lean", lean, "max_conns", most, f"files open {before}, then {after}; exit {code}", "NO io_uring HERE, the lean loop was not tried" if fell_back else "", flush=True)
for lean in "01":
    for most in (20000, 40): trial(lean, most)
sys.exit(bool(bad))
