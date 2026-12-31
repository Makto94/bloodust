"""A stop while requests are at work, and a page that meets other transactions with most of its trips spent.
stop.py PROGRAM "psql command": the database is emptied first."""
import http.client, os, signal, socket, subprocess, sys, threading, time
PROGRAM, PSQL = sys.argv[1], sys.argv[2].split(); bad = 0
def sql(text): return subprocess.run([*PSQL, text], capture_output=True, text=True, check=True).stdout.strip()
def must(what, ok, more=""):
    global bad; bad += not ok; print("ok   " if ok else "WRONG", what, more, flush=True)
def ask(path, method="POST"):
    c = http.client.HTTPConnection("127.0.0.1", 8080, timeout=30)
    try: c.request(method, path); return c.getresponse().status
    except (OSError, http.client.HTTPException): return 0
    finally: c.close()
def start(**more):
    log = open("stop.err", "w+"); p = subprocess.Popen([PROGRAM], stderr=log, env={**os.environ, "SECRET": "s" * 40, "PORT": "8080", **more})
    for _ in range(100):
        if ask("/up", "GET") == 200: return p, log
        time.sleep(.05)
    log.seek(0); sys.exit("it does not start: " + log.read()[-400:])
def together(paths):
    got = [None] * len(paths); ts = [threading.Thread(target=lambda i=i, p=p: got.__setitem__(i, ask(p))) for i, p in enumerate(paths)]; [t.start() for t in ts]; return got, ts
def stop(p, log, got, ts):
    time.sleep(.5); began = time.time(); p.send_signal(signal.SIGTERM); [t.join() for t in ts]; status = p.wait(40); log.seek(0); return time.time() - began, status, log.read()
sql("DROP SCHEMA public CASCADE; CREATE SCHEMA public")
for workers in ("0", "2"):
    p, log = start(WORKERS=workers); base = 10 * int(workers)
    # Beside one who never finishes to ask: the count of the requests at work, and not that one, decides how long it goes on.
    half = socket.create_connection(("127.0.0.1", 8080)); half.sendall(b"POST /tally HTTP/1.1\r\nHost: a\r\nContent-Le")
    got, ts = together([f"/pay/{base + 1}/7500", f"/pay/{base + 2}/7500"]); took, status, said = stop(p, log, got, ts)
    must(f"a stop lets long work end and be written down (workers {workers})", got == [204, 204] and sql(f"select count(*) from moved where id > {base} and id < {base + 9}") == "2", f"{got} {took:.1f} s")
    half.close(); must("and says nothing was cut", status == 0 and "the stop cut" not in said, f"{status}")
p, log = start(); took, status, _ = stop(p, log, [], []); must("with nobody waiting it is quick", status == 0 and took < 1.5, f"{took:.2f} s")
for workers in ("0", "2"):
    sql("truncate done; delete from dust_job"); p, log = start(WORKERS=workers); ask("/job/charge/3000"); ask("/job/job/2")
    while log.seek(0) or "begin sleep" not in log.read(): time.sleep(.05)
    took, status, said = stop(p, log, [], [])
    must(f"a stop lets the job at hand end, once (workers {workers})", status == 0 and took < 6 and said.count("begin sleep") == 1 and sql("select times from done where id = 1") == "1"
         and sql("select count(*) from dust_job where name = 'charge'") == "0" and "no jobs" not in said, f"{took:.1f} s {said[-200:]!r}")
p, log = start(); mute = socket.create_connection(("127.0.0.1", 8080)); half = socket.create_connection(("127.0.0.1", 8080)); half.sendall(b"POST /tally HTTP/1.1\r\nHost: a\r\nContent-Le")
took, status, _ = stop(p, log, [], []); must("a client that says nothing does not hold it for long", status == 0 and took < 7, f"{took:.2f} s"); mute.close(); half.close()
p, log = start(); end = time.time() + 1.5; sql("truncate seat")
def sitters(k):
    while time.time() < end + .3: ask(f"/sit/{k}")
ts = [threading.Thread(target=sitters, args=(k,)) for k in range(12)]; [t.start() for t in ts]; time.sleep(1); took, status, said = stop(p, log, [], ts)
must("whoever has had an answer is not called cut", status == 0 and "the stop cut" not in said, said[-200:])
p, log = start(DRAIN="1000"); got, ts = together(["/pay/99/5000"]); took, status, said = stop(p, log, got, ts)
must("what a short stop cuts is in the log", got == [0] and "POST /pay/{id}/{ms}: the stop cut 1" in said, f"{got} {took:.1f} s {said[-200:]!r}")
p, log = start(); end = time.time() + 6; met = []
def crowd():
    while time.time() < end: ask("/tally"); time.sleep(.15)
other = threading.Thread(target=crowd); other.start()
while time.time() < end: met.append(ask("/tally/55"))
other.join(); p.send_signal(signal.SIGTERM); p.wait(40); log.seek(0); said = log.read()
must("a page that meets others late has all its trips again", met and set(met) == {204}, f"{len(met)} {set(met)} {said[-200:]!r}")
sys.exit(bool(bad))
