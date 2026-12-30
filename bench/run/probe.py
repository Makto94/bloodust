# probe.py TABLE SECONDS: 32 clients ask rows they choose; every outcome is timed and every body is compared.
# Prints outcomes per second, the longest wait, and answers that belong to somebody else (must be 0).
import http.client, json, random, sys, threading, time
table = dict(tuple(map(int, l.split("|"))) for l in open(sys.argv[1]) if l.strip())
end = time.time() + float(sys.argv[2]); t0 = time.time(); lock = threading.Lock()
per, total, longest, wrong = {}, {}, (0.0, ""), 0
def worker(seed):
    global longest, wrong
    rng, c = random.Random(seed), None
    while time.time() < end:
        want, s = rng.randint(1, 10000), time.time()
        try:
            if c is None: c = http.client.HTTPConnection("127.0.0.1", 8080, timeout=9)
            c.request("GET", "/db?id=%d" % want); r = c.getresponse(); body = r.read(); key = str(r.status)
            if r.status == 200:
                try: ok = json.loads(body) == {"id": want, "randomNumber": table[want]}
                except ValueError: ok = False
                if not ok:
                    key = "WRONG"
        except TimeoutError: key = "HUNG"; c = None
        except Exception: key = "closed"; c = None
        d = time.time() - s
        with lock:
            b = per.setdefault(int(s - t0), {}); b[key] = b.get(key, 0) + 1; total[key] = total.get(key, 0) + 1
            if key == "WRONG": wrong += 1
            if d > longest[0]: longest = (d, key)
        time.sleep(0.002)
t = [threading.Thread(target=worker, args=(s,)) for s in range(32)]
[x.start() for x in t]; [x.join() for x in t]
print("  per second:", " ".join("%d:%s" % (k, ",".join("%s=%d" % kv for kv in sorted(per[k].items()))) for k in sorted(per)))
print("  total:", total, "| longest wait %.2f s (%s) | wrong %d" % (longest[0], longest[1], wrong), "|", "OK" if wrong == 0 and "HUNG" not in total and longest[0] < 2.5 else "FAIL")
