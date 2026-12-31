"""PostgreSQL closes the held connections at rest, while other requests never pause.  stale.py PROGRAM "psql command"
Who pays next must not notice: no 503 (400 and 409 are the refusals that some numbers are made for)."""
import collections, os, signal, subprocess, sys, threading, time, urllib.error, urllib.request
PROGRAM, PSQL = sys.argv[1], sys.argv[2].split()
def sql(text): return subprocess.run([*PSQL, text], capture_output=True, text=True, check=True).stdout.strip()
def ask(path, method="GET"):
    try: return urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8080" + path, method=method), timeout=10).status
    except urllib.error.HTTPError as e: return e.code
    except OSError: return 0
p = subprocess.Popen([PROGRAM], env={**os.environ, "HELD": "4", "LINKS": "2"}, stderr=subprocess.DEVNULL)
while ask("/hello/a") != 200: time.sleep(.05)
end = time.time() + 6
def busy():
    while time.time() < end: ask("/slow/100")
crowd = [threading.Thread(target=busy) for _ in range(16)] + [threading.Thread(target=ask, args=(f"/pay/{100 + i}", "POST")) for i in range(24)]
for t in crowd: t.start()
time.sleep(1); closed = sql("select count(pg_terminate_backend(pid)) from pg_stat_activity where application_name = 'twins' and state = 'idle' and query ~* '^(commit|rollback)'")
time.sleep(2); seen = collections.Counter(ask(f"/pay/{200 + i}", "POST") for i in range(12))
for t in crowd: t.join()
p.send_signal(signal.SIGTERM); code = p.wait(15); ok = int(closed) > 0 and not {0, 500, 503} & set(seen) and code == 0
print("ok   " if ok else "WRONG", f"{closed} closed at rest, then", dict(seen), "exit", code); sys.exit(not ok)
