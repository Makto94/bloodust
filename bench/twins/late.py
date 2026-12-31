"""What a skeptic found: late.py PROGRAM "psql command".  The limit of the server is 3 s, its connections are 2.
Who waits too long must not take along those behind; a stop must let the slow ones out; a second copy must not start."""
import http.client, os, signal, subprocess, sys, threading, time
PROGRAM, PSQL = sys.argv[1], sys.argv[2].split(); bad = 0
def sql(text): return subprocess.run([*PSQL, text], capture_output=True, text=True, check=True).stdout.strip()
def must(what, ok, more=""):
    global bad; bad += not ok; print("ok   " if ok else "WRONG", what, more, flush=True)
def ask(path, method="GET"):
    began = time.time(); c = http.client.HTTPConnection("127.0.0.1", 8080, timeout=30)
    try: c.request(method, path); s = c.getresponse(); s.read(); return s.status, time.time() - began
    except (OSError, http.client.HTTPException): return 0, time.time() - began
def start(**env):
    p = subprocess.Popen([PROGRAM], env={**os.environ, **env}, stderr=open("late.err", "w")); time.sleep(1); return p
def later(out, *a): t = threading.Thread(target=lambda: out.append(ask(*a))); t.start(); return t
def said(): return open("late.err").read()
p = start(LINKS="1"); old, new = [], []
ts = [later(old, "/slow/2000") for _ in range(2)]; time.sleep(2.7); ts += [later(new, "/ask/a"), later(new, "/write/1", "POST")]; [t.join() for t in ts]
must("two waits of two seconds: the second is late", sorted(s for s, _ in old) == [200, 504], str(old))
must("who came after them is not", sorted(s for s, _ in new) == [200, 201] and all(w < 2 for _, w in new), str(new)); must("and it is told", "no answer in time" in said() and "ended" not in said(), said())
must("a query past the limit: 504, and the next goes", ask("/slow/9000")[0] == 504 and ask("/ask/a")[0] == 200); p.terminate(); p.wait()
p = start(HELD="0"); must("a transaction without connections is explained", ask("/pay/3", "POST")[0] == 500 and "`hold` needs `Options.held_links`" in said(), said())
out = []; t = later(out, "/slow/2500"); time.sleep(.3); p.send_signal(signal.SIGTERM); t.join(); must("a stop lets a slow one out", out[0][0] == 200 and p.wait() == 0, str(out))
for env in ({"WORKERS": "2"}, {"REACTORS": "2"}):
    p = start(**env); q = subprocess.run([PROGRAM], env={**os.environ, **env}, capture_output=True, text=True, timeout=9); must(f"a second copy does not start {env}", q.returncode == 1 and "port 8080" in q.stderr, q.stderr.strip())
    must("the first goes on", all(ask("/ask/a")[0] == 200 for _ in range(20))); p.terminate(); p.wait(); q = start(**env); must("and a new one starts at once", ask("/ask/a")[0] == 200); q.terminate(); q.wait()
os.remove("late.err"); sys.exit(bool(bad))
