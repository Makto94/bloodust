# Outside judge: concurrent requests, every answer compared with the table. Red unless 6400 of 6400 are ok.
import http.client, json, random, sys, threading
table = dict(tuple(map(int, l.split("|"))) for l in open(sys.argv[1]) if l.strip())
assert len(table) == 10000
N = 6400
tally = {"ok": 0, "bad_status": 0, "bad_body": 0, "bad_id": 0, "bad_number": 0, "no_answer": 0}
lock = threading.Lock()
def judge(want, status, body):
    if status != 200: return "bad_status"
    if b"\0" in body: return "bad_body"
    try: w = json.loads(body)
    except ValueError: return "bad_body"
    if set(w) != {"id", "randomNumber"}: return "bad_body"
    if want is not None and w["id"] != want: return "bad_id"
    if table.get(w["id"]) != w["randomNumber"]: return "bad_number"
    return "ok"
def worker(seed):
    rng, c = random.Random(seed), http.client.HTTPConnection("127.0.0.1", 8080, timeout=10)
    for i in range(N // 32):
        want = rng.randint(1, 10000) if i % 2 == 0 else None   # asked id / server-chosen id
        try:
            c.request("GET", "/db" if want is None else "/db?id=%d" % want)
            r = c.getresponse(); key = judge(want, r.status, r.read())
        except Exception:
            key = "no_answer"; c.close(); c = http.client.HTTPConnection("127.0.0.1", 8080, timeout=10)
        with lock: tally[key] += 1
t = [threading.Thread(target=worker, args=(s,)) for s in range(32)]
[x.start() for x in t]; [x.join() for x in t]
green = tally["ok"] == N and sum(tally.values()) == N
print(" ".join("%s=%d" % kv for kv in tally.items()), "GREEN" if green else "RED")
sys.exit(0 if green else 1)
