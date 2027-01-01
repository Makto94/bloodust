"""PostgreSQL restarts under numbered writes.  away.py PROGRAM "psql command" "restart command" [TIMES]
Only who was already on the way may hear 503: at most two rounds of clients for each restart. Nothing written twice, nothing confirmed and missing."""
import collections, http.client, itertools, os, signal, subprocess, sys, threading, time
PROGRAM, PSQL, RESTART = sys.argv[1], sys.argv[2].split(), sys.argv[3]; TIMES = int(sys.argv[4]) if len(sys.argv) > 4 else 5
CLIENTS = 64; ids = itertools.count(1); said = {}; stop = False
def sql(text): return subprocess.run([*PSQL, text], capture_output=True, text=True, check=True).stdout.split()
def client():
    c = None
    while not stop:
        n = next(ids); said[n] = 0
        try:
            c = c or http.client.HTTPConnection("127.0.0.1", 8080, timeout=10)
            c.request("POST", f"/write/{n}"); r = c.getresponse(); r.read(); said[n] = r.status
        except (OSError, http.client.HTTPException): c = None
bad = 0
for lean in ("1", "0"):
    sql("truncate twin_written"); said.clear(); stop = False
    p = subprocess.Popen([PROGRAM], env={**os.environ, "LEAN": lean, "LINKS": "2"}, stderr=subprocess.DEVNULL)
    time.sleep(1); crowd = [threading.Thread(target=client) for _ in range(CLIENTS)]
    for t in crowd: t.start()
    for _ in range(TIMES):
        time.sleep(1); subprocess.run(RESTART, shell=True, check=True, stdout=subprocess.DEVNULL)
    time.sleep(2); stop = True
    for t in crowd: t.join()
    p.send_signal(signal.SIGTERM); code = p.wait(20)
    rows = collections.Counter(map(int, sql("select id from twin_written"))); fine = {n for n, s in said.items() if 200 <= s < 300}
    lost = len(fine - rows.keys()); twice = sum(1 for k in rows.values() if k > 1); refused = len(said) - len(fine); others = {s for s in said.values() if not 200 <= s < 300} - {503}
    ok = len(fine) > 1000 and not lost and not twice and not others and refused <= 2 * CLIENTS * TIMES and code == 0; bad |= not ok
    print("ok   " if ok else "WRONG", f"lean={lean}: {len(fine)} written, {refused} refused in {TIMES} restarts, other answers {others or 'none'}, missing {lost}, twice {twice}, exit {code}")
sys.exit(bad)
