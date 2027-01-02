"""Slow pages beside quick ones, without `quick_ms` and with it.
quick.py PROGRAM "psql command" ["command that restarts PostgreSQL"]: the database is emptied first. LEAN=1 tries the lean front."""
import collections, http.client, os, re, signal, socket, subprocess, sys, threading, time
PROGRAM, PSQL = sys.argv[1], sys.argv[2].split(); RESTART = sys.argv[3] if len(sys.argv) > 3 else ""; bad = 0
def sql(text): return subprocess.run([*PSQL, text], capture_output=True, text=True, check=True).stdout.strip()
def must(what, ok, more=""):
    global bad; bad += not ok; print("ok   " if ok else "WRONG", what, more, flush=True)
def ask(path, method="GET"):
    c = http.client.HTTPConnection("127.0.0.1", 8080, timeout=60); began = time.time()
    try: c.request(method, path); a = c.getresponse(); a.read(); return a.status, time.time() - began
    except (OSError, http.client.HTTPException): return 0, time.time() - began
    finally: c.close()
def start(quick, **more):
    log = open("quick.err", "w+"); p = subprocess.Popen([PROGRAM], stderr=log, env={**os.environ, "SECRET": "s" * 40, "PORT": "8080", "REACTORS": "1", "QUICK": quick, **more})
    for _ in range(100):
        if ask("/up")[0] == 200: return p, log
        time.sleep(.05)
    log.seek(0); sys.exit("it does not start: " + log.read()[-400:])
def together(many, path, method="GET"):
    got = [None] * many; ts = [threading.Thread(target=lambda i=i: got.__setitem__(i, ask(path.replace("N", str(i)), method))) for i in range(many)]; [t.start() for t in ts]; return got, ts
def ended(got, ts): [t.join() for t in ts]; return dict(collections.Counter(s for s, _ in got)), max(t for _, t in got)
def stop(p, log): p.send_signal(signal.SIGTERM); code = p.wait(40); log.seek(0); return code, log.read()
def locked(table, seconds): p = subprocess.Popen([*PSQL, f"BEGIN; LOCK {table}; SELECT pg_sleep({seconds}); COMMIT"], stdout=subprocess.DEVNULL); time.sleep(.3); return p
def quiet():
    while ask("/sleep/5")[1] > .2: time.sleep(.1)
def cut(which): sql(f"SELECT count(pg_terminate_backend(pid)) FROM pg_stat_activity WHERE pid <> pg_backend_pid() AND backend_type = 'client backend' AND {which}")
sql("DROP SCHEMA public CASCADE; CREATE SCHEMA public"); ids = iter(range(100, 1 << 40, 100))
for quick in ("", "250"):
    print(f"--- quick_ms {quick or 'off'}"); on = quick != ""; p, log = start(quick); base = next(ids)
    slow = together(12, "/sleep/3000"); time.sleep(.3); short = ended(*together(40, "/sleep/5")); slow = ended(*slow)
    if on: must("twelve slow pages and forty quick ones all arrive", (slow[0], short[0]) == ({200: 12}, {200: 40}), f"{slow} {short}")
    else: must("slow pages take the quick ones with them", short[0].get(504, 0) > 0, f"{slow} {short}")
    quiet(); lock = locked("moved", 1); pay, move = together(1, f"/pay/{base + 1}/10", "POST"), together(1, f"/move/{base + 2}/1/2/5", "POST"); got = ended(*pay), ended(*move); lock.wait()
    must("a payment and a purchase wait for a locked table", got[0][0] == {204: 1} and got[1][0] == {201: 1} and sql(f"SELECT count(*) FROM moved WHERE id IN ({base + 1}, {base + 2})") == "2", str(got))
    lock = locked("seat", 1); got = ended(*together(20, f"/swallow/{base}", "POST")); lock.wait(); must("so do twenty forms", got[0] == {201: 20} and sql(f"SELECT count(*) FROM seat WHERE who = {base}") == "20", str(got)); sql("TRUNCATE seat")
    got = ask("/count/600"); must("a page that counts itself counts once", got[0] == 200 and sql("SELECT hits FROM dust_hit WHERE key LIKE '%count'") == "1", str(got)); sql("TRUNCATE dust_hit")
    must("it was stopped and asked again" if on else "it was not stopped", (got[1] > .84) == on, f"{got[1]:.2f} s")
    got = ask(f"/write/{base + 3}/600"), ask(f"/at-once/{base + 4}/600"); must("one that writes leaves one row", [s for s, _ in got] == [200, 200] and sql(f"SELECT count(*) FROM moved WHERE id IN ({base + 3}, {base + 4})") == "2", str(got))
    got = ask("/held/600"), ask("/after-work/600"); must("in a transaction and after work nothing is stopped", all(s == 200 and t < .84 for s, t in got), str(got))
    one = socket.create_connection(("127.0.0.1", 8080)); one.sendall(f"GET /write/{base + 5}/1500 HTTP/1.1\r\nHost: a\r\n\r\n".encode()); time.sleep(.5); one.close(); time.sleep(1.5)
    must("a visitor who leaves changes nothing for the others", ask("/sleep/5")[0] == 200 and sql(f"SELECT count(*) FROM moved WHERE id = {base + 5}") == "1")
    got = together(1, "/sleep/700"); time.sleep(.12); cut("state = 'idle'"); got = ended(*got); must("the slow connections may have died while they rested", got[0] == {200: 1}, str(got))
    got = together(5, f"/write/{base + 1}N/2000"); time.sleep(.9 if on else .4); began = time.time()
    if RESTART: subprocess.run(RESTART, shell=True, check=True, stdout=subprocess.DEVNULL)
    else: cut("true")
    got = ended(*got); rows = sql(f"SELECT count(*), count(DISTINCT id) FROM moved WHERE id BETWEEN {base + 1}0 AND {base + 1}4"); must("PostgreSQL that restarts is a 503, and nothing is written twice", set(got[0]) <= {200, 503} and got[0].get(503, 0) > 0 and rows.split("|")[0] == rows.split("|")[1], f"{got} rows {rows}")
    for _ in range(100):
        if ask("/sleep/5")[0] == 200: break
        time.sleep(.05)
    got = together(1, "/sleep/1500"); time.sleep(.6); code, said = stop(p, log); got = ended(*got); must("a stop lets it end", got[0] == {200: 1} and code == 0 and "the stop cut" not in said, f"{got} exit {code}")
    lost = [x for x in said.splitlines() if "ended before the answer" in x and " trips: " not in x]; must("those who lost PostgreSQL are a line", len(lost) in (1, 2), str(lost))
    p, log = start(quick); got = ended(*together(30, "/sleep/400")); calm = ask("/sleep/400"); got2 = together(3, "/sleep/900"); time.sleep(.15); cut("true"); [x.join() for x in got2[1]]; code, said = stop(p, log); rests = said.count("`quick_ms` rests")
    must("when all is slow it stops asking twice, and says so" if on else "no word of it without the option", (rests == 1 and calm[1] < .64) if on else rests == 0, f"{got} then {calm}")
    must("a stop tells of those who were lost just before it", "GET /sleep/{ms}: the connection to PostgreSQL ended before the answer: 503 to 3 requests in a second, this one first" in said, said[-300:])
p, log = start("250"); got = ask("/sleep/20"), ask("/up"); stop(p, log); must("a quick page is as it was", [s for s, _ in got] == [200, 200])
q = subprocess.run([PROGRAM], capture_output=True, text=True, env={**os.environ, "SECRET": "s" * 40, "QUICK": "5000"}); must("a limit that is no shorter is refused at the start", q.returncode == 1 and "quick_ms" in q.stderr, q.stderr.strip())
os.remove("quick.err"); sys.exit(bool(bad))
