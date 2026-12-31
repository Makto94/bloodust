"""Workers that fall while others serve.  crew.py PROGRAM "psql command"  (its environment goes to the program)
A bug must cut only the connections of its own worker, a new worker must take its place, and nobody may stay behind."""
import os, shutil, signal, socket, subprocess, sys, threading, time
PROGRAM, PSQL = sys.argv[1], sys.argv[2].split(); bad = 0
def sql(text): return subprocess.run([*PSQL, text], capture_output=True, text=True, check=True).stdout.split()
def must(what, ok, more=""):
    global bad; bad += not ok; print("ok   " if ok else "WRONG", what, more)
def get(path, method=b"GET", wait=5):
    try:
        with socket.create_connection(("127.0.0.1", 8080), wait) as s:
            s.sendall(method + b" " + path + b" HTTP/1.1\r\nHost: a\r\nConnection: close\r\nContent-Length: 0\r\n\r\n"); got = b""
            while part := s.recv(65536): got += part
            return int(got.split()[1]) if got else 0
    except OSError: return 0
def family(pid): return [int(p) for p in subprocess.run(["pgrep", "-P", str(pid)], capture_output=True, text=True).stdout.split()]
def alive(pid):
    try: return open(f"/proc/{pid}/stat").read().split(")")[1].split()[0] != "Z"
    except OSError: return False
def start(**more):
    p = subprocess.Popen([PROGRAM], env={**os.environ, **more}, stderr=open("crew.err", "w"))
    for _ in range(100):
        if get(b"/ask/a") == 200: break
        if p.poll() is not None: break
        time.sleep(0.05)
    return p

p = start(WORKERS="4"); time.sleep(0.5); must("four workers", len(family(p.pid)) == 4)
seen = {}; yes = set(); lock = threading.Lock(); end = time.time() + 10; n = iter(range(1, 1 << 40))
def client():
    while time.time() < end:
        with lock: i = next(n)
        s = get(b"/write/%d" % i, b"POST")
        with lock: seen[s] = seen.get(s, 0) + 1; s == 201 and yes.add(i)
threads = [threading.Thread(target=client) for _ in range(16)]
for t in threads: t.start()
falls = 0
while time.time() < end - 1: get(b"/trap"); falls += 1; time.sleep(0.9)
for t in threads: t.join()
stored = {int(x) for x in sql("select id from twin_written")}
must("others go on while workers fall", seen.get(201, 0) > 500 and set(seen) <= {201, 0} and seen.get(0, 0) < falls * 20, f"{seen} after {falls} falls")
must("no confirmed write is missing", not yes - stored)
time.sleep(5.5); must("everybody is back", len(family(p.pid)) == 4 and all(get(b"/ask/a") == 200 for _ in range(40)))

slow = []; t = threading.Thread(target=lambda: slow.append(get(b"/slow/800"))); t.start(); time.sleep(0.3)
crew = family(p.pid); began = time.time(); p.send_signal(signal.SIGTERM); code = p.wait(15); t.join()
must("a stop lets the last answer out", slow == [200], str(slow)); must("then all leave", code == 0 and not any(map(alive, crew)), f"exit {code} in {time.time() - began:.2f} s")

p = start(WORKERS="2"); crew = family(p.pid); p.kill(); p.wait(); time.sleep(4)
must("a killed leader leaves no orphans", len(crew) == 2 and not any(map(alive, crew)))
p = start(WORKERS="2", TWINS_URL="postgres://nobody:no@127.0.0.1:1/x?sslmode=disable"); code = p.wait(20)
must("a crew that cannot start says why", code == 1 and "refused" in open("crew.err").read(), open("crew.err").read().strip().splitlines()[-1])

p = start(WORKERS="4"); began = time.time()
for _ in range(40): get(b"/trap"); time.sleep(0.05)
time.sleep(1); must("a bug met again and again does not end the crew", p.poll() is None and get(b"/ask/a") == 200, f"40 falls in {time.time() - began:.1f} s"); p.send_signal(signal.SIGTERM); p.wait(15)
real = PROGRAM; PROGRAM = "./crew.copy"; shutil.copy(real, PROGRAM); p = start(WORKERS="2"); shutil.copy(real, "crew.new"); os.replace("crew.new", PROGRAM)
for _ in range(3): get(b"/trap"); time.sleep(0.6)
must("workers come back after a deploy replaced the program", len(family(p.pid)) == 2 and get(b"/ask/a") == 200); os.remove(PROGRAM); get(b"/trap"); time.sleep(1)
must("and after it was deleted", len(family(p.pid)) == 2 and get(b"/ask/a") == 200); p.send_signal(signal.SIGTERM); must("and leave", p.wait(15) == 0)
os.remove("crew.err"); sys.exit(bool(bad))
