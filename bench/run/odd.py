# odd.py TABLE: clients that misbehave. Runs aborters next to the outside judge's kind of check.
import json, random, re, socket, struct, sys, threading, time
table = dict(tuple(map(int, l.split("|"))) for l in open(sys.argv[1]) if l.strip())
def conn():
    s = socket.create_connection(("127.0.0.1", 8080), timeout=5); return s
def req(p): return ("GET %s HTTP/1.1\r\nHost: x\r\n\r\n" % p).encode()
def read_n(s, n):
    buf, out = b"", []
    while len(out) < n:
        m = re.match(rb"HTTP/1\.1 (\d+)[^\r]*\r\n(.*?)\r\n\r\n", buf, re.S)
        if m:
            size = int(re.search(rb"Content-Length: (\d+)", m[2])[1]); stop = m.end() + size
            if len(buf) >= stop: out.append((int(m[1]), buf[m.end():stop])); buf = buf[stop:]; continue
        got = s.recv(65536)
        if not got: out.append((0, b"closed")); break
        buf += got
    return out
row = lambda i: (200, json.dumps({"id": i, "randomNumber": table[i]}, separators=(",", ":")).encode())
hello = (200, b'{"message":"Hello, World!"}')
s = conn(); s.sendall(req("/db?id=1") + req("/json") + req("/db?id=-1") + req("/db?id=2") + req("/db?id=x") + req("/db?id=10000"))
got = read_n(s, 6); want = [row(1), hello, 404, row(2), 400, row(10000)]
print("  pipelined:", "OK" if all(g == w or g[0] == w for g, w in zip(got, want)) and len(got) == 6 else ("FAIL", got))
s = conn(); s.sendall(req("/db?id=5")); s.shutdown(socket.SHUT_WR); print("  half closed:", "OK" if read_n(s, 1) == [row(5)] else "no answer")
stop = time.time() + 6; aborted = [0]; bad = []; good = [0]; lock = threading.Lock()
def aborter(seed):
    rng = random.Random(seed)
    while time.time() < stop:
        s = conn(); s.sendall(req("/db?id=%d" % rng.randint(1, 10000)) * rng.randint(1, 3))
        if rng.random() < .5: s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))   # RST
        s.close()
        with lock: aborted[0] += 1
def honest(seed):
    rng, s = random.Random(seed), conn()
    while time.time() < stop:
        i = rng.randint(1, 10000); s.sendall(req("/db?id=%d" % i)); g = read_n(s, 1)
        with lock:
            if g == [row(i)]: good[0] += 1
            else: bad.append((i, g))
t = [threading.Thread(target=aborter, args=(k,)) for k in range(12)] + [threading.Thread(target=honest, args=(k,)) for k in range(100, 116)]
[x.start() for x in t]; [x.join() for x in t]
print("  clients that vanish: aborted %d, honest answers %d, wrong %d" % (aborted[0], good[0], len(bad)), "OK" if not bad and good[0] > 100 else ("FAIL", bad[:2]))
