"""Large bodies to PostgreSQL and back, many at once.  big.py SECONDS [CLIENTS]
Every answer must be the one of its own request, byte by byte."""
import collections, http.client, random, sys, threading, time
end = time.time() + float(sys.argv[1]); seen = collections.Counter(); wrong = []
def client(k):
    r = random.Random(k); c = None
    while time.time() < end:
        body = ((b"%d-" % r.randrange(10**9)) * 25000)[:r.choice([3000, 65536, 199000, 199000])]
        try:
            c = c or http.client.HTTPConnection("127.0.0.1", 8080, timeout=20); c.request("POST", "/store", body)
            a = c.getresponse(); got = a.read(); seen[a.status] += 1
            if a.status == 200 and got != body: wrong.append((len(got), len(body)))
        except Exception as e: seen[type(e).__name__] += 1; c = None
crowd = [threading.Thread(target=client, args=(i,)) for i in range(int(sys.argv[2]) if len(sys.argv) > 2 else 60)]
for t in crowd: t.start()
for t in crowd: t.join()
ok = not wrong and seen[200] > 100 and seen[200] > 20 * (sum(seen.values()) - seen[200])
print("ok   " if ok else "WRONG", "large bodies", dict(seen), "wrong", wrong[:3]); sys.exit(not ok)
