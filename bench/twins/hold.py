"""Money moved in transactions of three rounds, while tables change and PostgreSQL drops its connections.
hold.py SECONDS "psql command": no money may appear or vanish, and what the client heard must be what PostgreSQL holds."""
import collections, http.client, random, subprocess, sys, threading, time
SECONDS, PSQL = float(sys.argv[1]), sys.argv[2].split()
def sql(text): return subprocess.run([*PSQL, text], capture_output=True, text=True, check=True).stdout.split()
lock = threading.Lock(); heard = {}; seen = collections.Counter(); ids = iter(range(1, 1 << 60)); wrong = []; calm = [True]; end = time.time() + SECONDS

def client(seed):
    rng = random.Random(seed); c = None
    while time.time() < end:
        with lock: n = next(ids)
        was = calm[0]
        try:
            c = c or http.client.HTTPConnection("127.0.0.1", 8080, timeout=15)
            c.request("POST", f"/pay/{n}")
            if rng.random() < 0.02: raise OSError("left")
            r = c.getresponse(); body = r.read(); status = r.status; why = r.getheader("x-why") or ""
            if status == 201 and body != b"%d" % n: wrong.append((n, body[:40]))
        except (OSError, http.client.HTTPException) as e: c and c.close(); c = None; status = 0; why = ""; "timed" in str(e) and wrong.append(("silence", n))
        with lock: heard[n] = status; seen["calm" if was and calm[0] else "storm", n % 10 if n % 10 in (5, 7) else "any", status, why] += 1
        if status == 201 and n % 40 == 1:
            # Another request must already see it: the answer comes after the COMMIT.
            if sql(f"select count(*) from twin_moves where id = {n}") != ["1"]: wrong.append(("answered before the commit", n))

def trouble():
    i = 0
    while time.time() < end - 2:
        time.sleep(1.2); calm[0] = False
        if i % 2: sql("select count(pg_terminate_backend(pid)) from pg_stat_activity where application_name = 'twins'")
        else: sql(f"alter table twin_money alter amount type {'numeric' if i % 4 else 'bigint'}")
        time.sleep(0.8); calm[0] = True; i += 1

threads = [threading.Thread(target=client, args=(i,)) for i in range(24)] + [threading.Thread(target=trouble)]
for t in threads: t.start()
for t in threads: t.join()
time.sleep(0.5)
stored = {int(x) for x in sql("select id from twin_moves")}; total, least = sql("select sum(amount) || ' ' || min(amount) from twin_money")[:2]
yes = {n for n, s in heard.items() if s == 201}; no = {n for n, s in heard.items() if s in (400, 402, 409, 500)}
for k, v in sorted(seen.items(), key=str): print(*k, v)
print("total", total, "least", least, "| confirmed", len(yes), "missing", len(yes - stored), "| refused", len(no), "of which stored", len(no & stored))
open_now = sql("select count(*) from pg_stat_activity where application_name = 'twins' and state like 'idle in transaction%'")
odd = [k for k in seen if k[0] == "calm" and k[1] == "any" and k[2] not in (201, 402, 0) and k[3] != "40001"] + [k for k in seen if k[1] == 7 and k[2] == 201] + [k for k in seen if k[1] == 5 and k[2] == 201]
print("left open", open_now, "odd", [(k, seen[k]) for k in odd], "wrong", wrong[:5])
sys.exit(bool(wrong or yes - stored or no & stored or float(total) != 8000 or float(least) < 0 or open_now != ["0"] or any(k[1] in (5, 7) or k[2] == 500 for k in odd) or len(yes) < 100))
