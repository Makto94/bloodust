"""Tries to make `dust` lose or repeat something.  break.py PROGRAM "psql command" [SECONDS]
The database is emptied first. The environment goes to the program."""
import collections, http.client, os, random, re, signal, subprocess, sys, threading, time
PROGRAM, PSQL = sys.argv[1], sys.argv[2].split(); SECS = float(sys.argv[3]) if len(sys.argv) > 3 else 8; bad = 0
def sql(text): return subprocess.run([*PSQL, text], capture_output=True, text=True, check=True).stdout.strip()
def must(what, ok, more=""):
    global bad; bad += not ok; print("ok   " if ok else "WRONG", what, more, flush=True)
class Client:
    def __init__(s): s.c = None
    def ask(s, path, method="GET", body=None, **headers):
        try:
            s.c = s.c or http.client.HTTPConnection("127.0.0.1", 8080, timeout=20); s.c.request(method, path, body, headers); a = s.c.getresponse(); return a.status, a.read().decode(), a.headers
        except (OSError, http.client.HTTPException): s.c = None; return 0, "", {}
def crowd(n, work):
    ts = [threading.Thread(target=work, args=(i,)) for i in range(n)]; [t.start() for t in ts]; return ts
sql("DROP SCHEMA public CASCADE; CREATE SCHEMA public"); os.environ.setdefault("SECRET", "s" * 40); os.environ["PORT"] = "8080"
log = open("dust.err", "w+"); p = subprocess.Popen([PROGRAM], stderr=log); one = Client()
for _ in range(100):
    if one.ask("/up")[0] == 200: break
    time.sleep(.05)
seen = collections.Counter(); yes = set(); lock = threading.Lock(); ids = iter(range(1, 1 << 40)); end = 0
def mover(k):
    c, r = Client(), random.Random(k)
    while time.time() < end:
        with lock: i = next(ids)
        a, b = r.sample(range(1, 4 if k % 2 else 9), 2); kind = "move" if k % 3 else "lock"
        s, _, _ = c.ask(f"/{kind}/{i}/{a}/{b}/{r.randint(1, 40)}", "POST")
        with lock: seen[s] += 1; s == 201 and yes.add(i)
def balance(when):
    must(f"no money made or lost {when}", sql("select sum(money) from purse") == "8000"); moved = {int(x) for x in sql("select id from moved").split()}
    must(f"every yes is saved {when}", not yes - moved, f"{dict(seen)} yes {len(yes)} saved {len(moved)}"); return moved
end = time.time() + SECS; ts = crowd(24, mover); tally = collections.Counter(); ts += crowd(3, lambda k: [tally.update([c.ask("/tally", "POST")[0]]) for c in [Client()] for _ in range(60)]); [Client().ask(f"/job/tally/{i}", "POST") for i in range(40)]; [t.join() for t in ts]; moved = balance("in peace"); time.sleep(3); must("a job that meets another transaction starts again too", sql("select count(*) from dust_job where name = 'tally'") == "0"); n = int(sql("select n from tally")); must("and counts once, with the pages beside it", 40 + tally[204] <= n <= 40 + tally[204] + tally[504], f"{n} {dict(tally)}")
must("what met another transaction was done again, not refused", seen[503] * 3 < seen[201] and not seen[0] and not seen[500]); must("and nothing was saved without a yes", moved == yes)
seen.clear(); end = time.time() + SECS; ts = crowd(24, mover)
while time.time() < end - 1: sql("select count(pg_terminate_backend(pid)) from pg_stat_activity where pid <> pg_backend_pid() and backend_type = 'client backend' and random() < .4"); time.sleep(.4)
[t.join() for t in ts]; time.sleep(3); moved = balance("while connections die")
for _ in range(120):
    if sql("select count(*) from dust_job") == "0": break
    time.sleep(.5)
must("every job of a saved request is done", sql("select count(*) from dust_job") == "0"); must("and once, whatever connection died", {int(x) for x in sql("select id from done").split()} == moved and sql("select max(times) from done") == "1")
[one.ask(f"/job/tick/{i}", "POST") for i in range(20)]; stop_at = time.time() + SECS
while time.time() < stop_at: sql("select count(pg_terminate_backend(pid)) from pg_stat_activity where pid <> pg_backend_pid() and backend_type = 'client backend' and random() < .6"); time.sleep(.05)
time.sleep(3); must("a job that repeats stays one", sql("select count(*), count(distinct input) from dust_job where name = 'tick'") == "20|20", sql("select max(id) from dust_job") + " jobs so far"); sql("delete from dust_job")
got = collections.Counter(); [t.join() for t in crowd(60, lambda i: got.update([Client().ask(f"/sit/{i}", "POST")[0]]))]
must("twenty seats, twenty people", sql("select count(*) from seat") == "20" and got[201] == 20 and set(got) <= {201, 409, 503}, str(dict(got)))
must("an answer that is not here cannot be made up", [one.ask(f"/swallow/{i}", "POST")[0] for i in range(8)] == [201] * 5 + [409] * 3 and sql("select count(*) from seat") == "25")
one.ask("/late/1", "POST"); must("a refusal at the very end is not a yes", one.ask("/late/1", "POST")[0] == 409 and sql("select count(*) from late") == "1")
done = next(iter(moved)); must("a refusal nobody read is not a yes", one.ask(f"/hidden/{done}", "POST")[0] == 409); must("an unread question is carried out", one.ask("/hidden/999999999", "POST")[0] == 201 and sql("select note from moved where id = 999999999") == "hidden")
s, text, _ = one.ask("/token", "POST"); a, b = text.split(); must("tokens are different, 32 digits", a != b and len(a) == 32); must("and never the same twice", len({one.ask("/token", "POST")[1] for _ in range(300)}) == 300)
_, first, h = one.ask("/session/one"); cookie = re.match("[^;]*", h["set-cookie"])[0]; must("the session comes back", one.ask("/session/two", cookie=cookie)[1] == "one", h["set-cookie"][-70:])
n = len(cookie) - 3; forged = cookie[:n] + ("0" if cookie[n] != "0" else "1") + cookie[n + 1:]; must("a changed cookie is worth nothing", one.ask("/session/x", cookie=forged)[1] == "nothing")
must("a stranger's form is refused", one.ask("/token", "POST", origin="https://evil.example")[0] == 403 and one.ask("/token", "POST", **{"sec-fetch-site": "cross-site"})[0] == 403 and one.ask("/token", "POST", origin="http://127.0.0.1:8080")[0] == 200)
began = time.time(); crowd(2, lambda i: Client().ask("/work/700")); time.sleep(.1); s = one.ask("/up")[0]; must("work does not hold up the others", s == 200 and time.time() - began < .4)
ts = crowd(6, lambda i: Client().ask("/work/2500")); time.sleep(.2); began = time.time(); s, text, _ = one.ask("/password", "POST"); must("slow work keeps nobody from signing in", (s, text) == (200, "true false") and time.time() - began < 1.2, f"{time.time() - began:.2f} s"); [t.join() for t in ts]
must("a handler that never ends is stopped", one.ask("/endless")[0] == 500); must("a statement out of the list is told", one.ask("/unlisted")[0] == 500 and "not in `statements`: SELECT 2" in open("dust.err").read())
must("paths", [one.ask(x, m)[0] for x, m in [("/sleep/x", "GET"), ("/nothing", "GET"), ("/token", "GET"), ("/sleep/%31", "GET"), ("/sleep/99999999999999999999", "GET")]] == [404, 404, 405, 200, 404])
t = crowd(1, lambda i: got.update({"last": Client().ask("/sleep/600")[0]})); time.sleep(.2); began = time.time(); p.send_signal(signal.SIGTERM); code = p.wait(20); t[0].join()
must("a stop lets the last answer out and ends", got["last"] == 200 and code == 0 and time.time() - began < 2, f"exit {code} in {time.time() - began:.2f} s")
p = subprocess.Popen([PROGRAM], stderr=log, env={**os.environ, "WORKERS": "2"}); time.sleep(1); one = Client(); must("it starts again on the same database", one.ask("/up")[0] == 200)
one.ask("/job/odd/1", "POST"); one.ask("/job/commit/1", "POST"); one.ask("/job/sleep/13000", "POST"); one.ask("/job/never/1", "POST"); time.sleep(16); said = open("dust.err").read()
must("a long job is done once", said.count("begin sleep 13000") == 1 and sql("select count(*) from dust_job where name = 'sleep'") == "0"); must("a job reads every type, and knows a refusal", "begin told true 23505" in said and sql("select count(*) from moved where id = 1000000") == "0"); must("a job refused at its COMMIT is kept", "(23505)" in said and sql("select tries > 0 from dust_job where name = 'commit'") == "t")
must("a job that gives up is kept and tried again", said.count("begin never") == 2 and sql("select tries from dust_job where name = 'never'") == "2")
p.terminate(); must("and stops", p.wait(20) == 0)
sql("create table twin (a int); insert into twin values (1), (1)"); more = {**os.environ, "MORE": "-- alone\nCREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS twin_once ON twin (a)"}; go = lambda: subprocess.run([PROGRAM, "migrate"], capture_output=True, text=True, env=more)
q = [go() for _ in range(3)]; must("an index that failed is never taken for a good one", [x.returncode for x in q] == [1, 1, 1] and "DROP INDEX CONCURRENTLY twin_once" in q[2].stderr and sql("select count(*) from dust_step") == "1", q[2].stderr.strip())
sql("create table other (a int); insert into other values (1), (1)"); subprocess.run([*PSQL, "create unique index concurrently a on other (a)"], capture_output=True); sql("drop index twin_once"); sql("truncate twin"); sql("insert into twin select generate_series(1, 400000)"); q = [subprocess.Popen([PROGRAM, "migrate"], env=more, stderr=subprocess.PIPE, text=True) for _ in range(4)]; must("four servers that start together make it once", [x.wait(60) for x in q] == [0] * 4 and sql("select indisvalid from pg_index where indexrelid = 'twin_once'::regclass") == "t", str([x.stderr.read().strip()[-60:] for x in q]))
sql("drop role if exists clerk; create role clerk login; grant usage on schema public to clerk; grant select on dust_step to clerk; grant select, insert, update, delete on dust_hit, dust_job to clerk"); url = os.environ["DATABASE_URL"].replace("postgres@", "clerk@"); q = subprocess.run([PROGRAM, "migrate"], capture_output=True, text=True, env={**more, "DATABASE_URL": url}); must("who owns nothing can serve", q.returncode == 0, q.stderr.strip()); sql("drop owned by clerk; drop role clerk")
old = sql("update dust_step set hash = 'x' where step = 1 returning step"); q = subprocess.run([PROGRAM, "migrate"], capture_output=True, text=True); must("a step that changed stops the start", q.returncode == 1 and "step 1 changed after it ran" in q.stderr, q.stderr.strip())
print("\n".join(l for l, _ in collections.Counter(re.sub(r"\d+", "N", x) for x in open("dust.err").read().splitlines()).most_common(12))); os.remove("dust.err"); sys.exit(bool(bad))
