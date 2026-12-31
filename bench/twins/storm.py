"""Everything at once against bench/twins on 127.0.0.1:8080.  storm.py SECONDS "psql command" "stop command"

Clients that pipeline, vanish, read slowly or send in pieces, while tables change and PostgreSQL drops its connections. Every
answer must belong to its request, every confirmed write must be there, and nothing may fail but what was made to."""
import collections, random, socket, subprocess, sys, threading, time

SECONDS, PSQL, STOP = float(sys.argv[1]), sys.argv[2], sys.argv[3]
def sql(text): return subprocess.run([*PSQL.split(), text], capture_output=True, text=True, check=True).stdout.split()
lock = threading.Lock(); seen = collections.Counter(); wrong = []; confirmed = set(); unknown = set(); refused = set(); ids = iter(range(1, 1 << 60)); phase = ["calm"]; stopping = [False]

class Gone(Exception): pass

class Client:
    def __init__(self): self.s = socket.create_connection(("127.0.0.1", 8080)); self.s.settimeout(20); self.f = self.s.makefile("rb")
    def reply(self):
        line = self.f.readline()
        if not line: raise Gone
        status, size = int(line.split()[1]), 0
        while (h := self.f.readline()) != b"\r\n":
            if not h: raise Gone
            if h.lower().startswith(b"content-length:"): size = int(h.split(b":")[1])
        body = self.f.read(size)
        if len(body) < size: raise Gone
        return status, body
    def close(self): self.f.close(); self.s.close()

def request(rng):
    with lock: n = next(ids)
    kind = rng.choice(["hello", "ask", "ask", "rows", "rows", "twice", "shape", "write", "big", "none", "chunked"])
    get = lambda path: b"GET %s HTTP/1.1\r\nHost: a\r\n\r\n" % path.encode()
    if kind == "hello": return kind, n, get(f"/hello/{n}"), lambda b: b.startswith(b"%d|" % n)
    if kind == "ask": return kind, n, get(f"/ask/{n}"), lambda b: b.startswith(b"%d|" % n)
    if kind == "rows": return kind, n, get(f"/rows/{n}"), lambda b: b == (b"%d" % n + b"x" * 80) * 700
    if kind == "twice": return kind, n, get(f"/twice/{n}"), lambda b: b == b"%d" % (n + 2)
    if kind == "shape": return kind, n, get("/shape"), lambda b: b == b"7"
    if kind == "write": return kind, n, b"POST /write/%d HTTP/1.1\r\nHost: a\r\nContent-Length: 0\r\n\r\n" % n, lambda b: b == b"1"
    if kind == "big": return kind, n, get("/big/400000"), lambda b: len(b) == 400_000
    if kind == "none": return kind, n, get("/none"), lambda b: True
    text = b"%d" % n
    return kind, n, b"POST /store HTTP/1.1\r\nHost: a\r\nTransfer-Encoding: chunked\r\n\r\n%x\r\n%s\r\n0\r\n\r\n" % (len(text), text), lambda b: b == text

GOOD = {"none": 404, "write": 201}

def client(seed):
    rng = random.Random(seed)
    while time.time() < end and not stopping[0]:
        sent = []
        try:
            c = Client()
            for _ in range(rng.randrange(1, 60)):
                sent = [request(rng) for _ in range(rng.choice([1, 1, 2, 4, 9]))]; data = b"".join(r[2] for r in sent); started = phase[0]
                if rng.random() < 0.15:
                    cut = rng.randrange(len(data)); c.s.sendall(data[:cut]); time.sleep(rng.random() / 200); data = data[cut:]
                c.s.sendall(data)
                if rng.random() < 0.03: raise Gone
                if rng.random() < 0.05: time.sleep(rng.random() / 5)
                while sent:
                    kind, n, _, fits = sent[0]; status, body = c.reply(); sent.pop(0); ended = phase[0]
                    with lock:
                        seen[(started if started == ended else "storm", kind if status not in (200, 201, 404) else "any", status)] += 1
                        if status == GOOD.get(kind, 200):
                            if not fits(body): wrong.append((kind, n, status, body[:60]))
                        elif status not in (500, 503, 504): wrong.append((kind, n, status, body[:60]))
                        if kind == "write": (confirmed if status == 201 else refused).add(n)
                if stopping[0]: break
            c.close()
        except (Gone, OSError) as e:
            with lock:
                unknown.update(r[1] for r in sent if r[0] == "write")
                if isinstance(e, TimeoutError): wrong.append(("silence", [r[0] for r in sent], phase[0]))
                seen[(phase[0], "cut", 0)] += 1

def trouble():
    kinds = ["bigint", "int", "text", "int"]; i = 0
    while time.time() < end - 3:
        time.sleep(1.5); phase[0] = f"alter"
        sql(f"alter table twin_shape alter v type {kinds[i % 4]} using v::{kinds[i % 4]}"); time.sleep(0.7); phase[0] = "calm"; i += 1
        time.sleep(1)
        if i % 3 == 0:
            phase[0] = "killed"; sql("select count(pg_terminate_backend(pid)) from pg_stat_activity where application_name = 'twins'"); time.sleep(1.2); phase[0] = "calm"

end = time.time() + SECONDS; threads = [threading.Thread(target=client, args=(i,), daemon=True) for i in range(48)] + [threading.Thread(target=trouble, daemon=True)]
for t in threads: t.start()
threads[-1].join(SECONDS + 30)
phase[0] = "stopping"; started = time.time(); stopping[0] = True; subprocess.run(STOP.split(), check=True, capture_output=True); took = time.time() - started
for t in threads: t.join(25)
if any(t.is_alive() for t in threads): wrong.append("a client is stuck")
stored = [int(x) for x in sql("select id from twin_written")]
for key, n in sorted(seen.items()): print(*key, n)
print("stopped in", round(took, 2), "s; writes confirmed", len(confirmed), "missing", len(confirmed - set(stored)), "twice", len(stored) - len(set(stored)), "refused", len(refused), "of which stored", len(refused & set(stored)), "cut", len(unknown))
calm = {k: n for k, n in seen.items() if k[0] == "calm" and k[2] in (500, 503, 504, 0) and k[1] != "cut"}
print("wrong", wrong[:8], "| failed while calm", calm); sys.exit(bool(wrong or confirmed - set(stored) or len(stored) != len(set(stored))))
