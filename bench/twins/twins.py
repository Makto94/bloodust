"""Sends the same bytes to the two fronts and compares what comes back.  twins.py record FILE | twins.py compare A B

Run `record` against each front on 127.0.0.1:8080, then compare the two files. Only the Date line may differ."""
import json, random, re, socket, sys

G = b"GET %s HTTP/1.1\r\nHost: a\r\n%s\r\n"
def get(path, more=b""): return G % (path, more)
def post(path, body, more=b""): return b"POST %s HTTP/1.1\r\nHost: a\r\nContent-Length: %d\r\n%s\r\n" % (path, len(body), more) + body
def chunked(path, *parts): return b"POST %s HTTP/1.1\r\nHost: a\r\nTransfer-Encoding: chunked\r\n\r\n" % path + b"".join(b"%x\r\n%s\r\n" % (len(p), p) for p in parts) + b"0\r\n\r\n"

C = b"Connection: close\r\n"
CASES = {
    "plain": get(b"/hello/ann?q=1", b"X-Mark: m\r\n" + C), "db": get(b"/ask/ann?q=1", C), "twice": get(b"/twice/5", C), "bad number": get(b"/twice/x", C),
    "missing": get(b"/none", C), "wrong method": post(b"/hello/ann", b"", C), "db wrong method": post(b"/ask/a", b"", C),
    "head": b"HEAD /hello/ann HTTP/1.1\r\nHost: a\r\n" + C + b"\r\n", "head db": b"HEAD /ask/ann HTTP/1.1\r\nHost: a\r\n" + C + b"\r\n",
    "head then get": b"HEAD /hello/a HTTP/1.1\r\nHost: a\r\n\r\n" + get(b"/hello/b", C), "options star": b"OPTIONS * HTTP/1.1\r\nHost: a\r\n" + C + b"\r\n",
    "absolute": b"GET http://a.b:80/hello/abs?z HTTP/1.1\r\nHost: a.b:80\r\n" + C + b"\r\n", "absolute db": b"GET http://a.b/ask/abs?z HTTP/1.1\r\nHost: a.b\r\n" + C + b"\r\n",
    "encoded": get(b"/hello/a%20b", C), "bad percent": get(b"/hello/a%zz", C), "encoded slash": get(b"/hello/a%2Fb", C), "empty param": get(b"/hello/", C), "fragment": get(b"/hello/a#b", C),
    "http 1.0": b"GET /hello/old HTTP/1.0\r\n\r\n", "http 1.0 db": b"GET /ask/old HTTP/1.0\r\n\r\n",
    "bye": get(b"/bye") + get(b"/hello/never"), "app close last": get(b"/bye", C),
    "pipelined": b"".join(get(b"/hello/%d" % i) for i in range(40)) + get(b"/hello/end", C),
    "pipelined db": b"".join(get(b"/ask/%d" % i) for i in range(20)) + get(b"/ask/end", C),
    "pipelined mixed": b"".join(get(b"/%s/%d" % (random.Random(i).choice([b"ask", b"hello", b"twice", b"none"]), i)) for i in range(40)) + get(b"/ask/end", C),
    "pipelined bodies": b"".join(post(p, b"b%d" % i) for i, p in enumerate([b"/body", b"/store"] * 10)) + get(b"/ask/end", C),
    "pipelined chunked": chunked(b"/store", b"one", b"two") + chunked(b"/body", b"three") + chunked(b"/store", b"four") + get(b"/hello/end", C),
    "close in the middle": get(b"/ask/a") + get(b"/ask/b", C) + get(b"/ask/c"), "leading crlf": b"\r\n" + get(b"/hello/a", C), "crlf between": get(b"/hello/a") + b"\r\n" + get(b"/ask/b", C),
    "body": post(b"/body", b"x" * 5000, C), "body db": post(b"/store", b"y" * 100_000, C), "body too large": post(b"/store", b"z" * 200_001, C), "no body": post(b"/store", b"", C),
    "bare host": b"GET http://a.b HTTP/1.1\r\nHost: a.b\r\n" + C + b"\r\n", "bare host query": b"GET http://a.b?x=1 HTTP/1.1\r\nHost: a.b\r\n" + C + b"\r\n", "options star query": b"OPTIONS *?a HTTP/1.1\r\nHost: a\r\n" + C + b"\r\n", "get star": get(b"*", C), "bad target stays": get(b"/hello/a%2Fb") + get(b"/hello/b", C),
    "large answers": get(b"/big/300000") + get(b"/big/2000000", C),
    "expect": post(b"/store", b"hello", b"Expect: 100-continue\r\n" + C), "expect inline": post(b"/body", b"hello", b"Expect: 100-continue\r\n" + C), "bad expect": post(b"/body", b"hello", b"Expect: magic\r\n" + C),
    "no host": b"GET /hello/a HTTP/1.1\r\n\r\n", "two hosts": b"GET /hello/a HTTP/1.1\r\nHost: a\r\nHost: b\r\n\r\n", "bad host": b"GET /hello/a HTTP/1.1\r\nHost: a b\r\n\r\n",
    "te and cl": b"POST /body HTTP/1.1\r\nHost: a\r\nContent-Length: 3\r\nTransfer-Encoding: chunked\r\n\r\n0\r\n\r\n", "two lengths": b"POST /body HTTP/1.1\r\nHost: a\r\nContent-Length: 3\r\nContent-Length: 4\r\n\r\nabcd",
    "negative length": b"POST /body HTTP/1.1\r\nHost: a\r\nContent-Length: -1\r\n\r\n", "huge length": b"POST /body HTTP/1.1\r\nHost: a\r\nContent-Length: 99999999999999999999999\r\n\r\n",
    "bad chunk": b"POST /store HTTP/1.1\r\nHost: a\r\nTransfer-Encoding: chunked\r\n\r\nzz\r\n", "unknown te": b"POST /body HTTP/1.1\r\nHost: a\r\nTransfer-Encoding: gzip\r\n\r\n", "bare lf": b"GET /hello/a HTTP/1.1\nHost: a\n\n",
    "space before colon": b"GET /hello/a HTTP/1.1\r\nHost : a\r\n\r\n", "folded": b"GET /hello/a HTTP/1.1\r\nHost: a\r\nX: 1\r\n 2\r\n\r\n", "nul": b"GET /hello/a HTTP/1.1\r\nHost: a\r\nX: \0\r\n\r\n",
    "bad version": b"GET /hello/a HTTP/3.0\r\nHost: a\r\n\r\n", "bad method": b"G@T /hello/a HTTP/1.1\r\nHost: a\r\n\r\n", "connect": b"CONNECT a:80 HTTP/1.1\r\nHost: a:80\r\n\r\n", "garbage": bytes(range(256)) * 4,
    "upgrade": get(b"/hello/a", b"Upgrade: websocket\r\nConnection: Upgrade, close\r\n"), "upgrade stays": get(b"/hello/a", b"Upgrade: websocket\r\nConnection: Upgrade\r\n") + get(b"/hello/b", C),
    "long target": get(b"/hello/" + b"a" * 70_000, C), "long header": get(b"/hello/a", b"X: " + b"a" * 70_000 + b"\r\n" + C), "many headers": get(b"/hello/a", b"X: 1\r\n" * 300 + C), "good then bad": get(b"/ask/a") + b"nonsense\r\n\r\n",
    "status 204": get(b"/odd/204") + get(b"/odd/304") + get(b"/odd/404", C),
}

def talk(data, cuts=(), half=False):
    s = socket.create_connection(("127.0.0.1", 8080)); s.settimeout(8); s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1); out = b""
    try:
        at = 0
        for cut in [*sorted(cuts), len(data)]:
            s.sendall(data[at:cut]); at = cut
            if cuts:
                s.settimeout(0.002)
                try: out += s.recv(1 << 20)
                except TimeoutError: pass
                s.settimeout(8)
        if half: s.shutdown(socket.SHUT_WR)
        while True:
            got = s.recv(1 << 20)
            if not got: out += b"<END>"; break
            out += got
    except TimeoutError: out += b"<SILENCE>"
    # A client that writes after the goodbye may meet a reset: the end all the same.
    except OSError: out += b"<END>"
    s.close()
    # The order of the headers carries no meaning.
    return re.sub(rb"(HTTP/1.1 \d+ [^\r]*\r\n)((?:[^\r]+\r\n)+)\r\n", lambda m: m[1] + b"".join(sorted(m[2].splitlines(True))) + b"\r\n", re.sub(rb"Date: [^\r]*", b"Date", out))

def record(path):
    out = {}
    for name, data in CASES.items():
        out[name] = talk(data)
        out[name + " / half closed"] = talk(data, half=True)
        rng = random.Random(name)
        for i in range(4):
            cuts = {rng.randrange(1, len(data)) for _ in range(rng.randrange(1, 9))} if len(data) > 1 else ()
            out[f"{name} / cut {i}"] = talk(data, cuts)
        if len(data) < 160: out[name + " / byte by byte"] = talk(data, range(1, len(data)))
    rng = random.Random(7)
    for i in range(300):
        data = bytearray(rng.choice([v for v in CASES.values() if len(v) < 3000]))
        for _ in range(rng.randrange(1, 4)):
            at = rng.randrange(len(data))
            rng.choice([lambda: data.__setitem__(at, rng.randrange(256)), lambda: data.__delitem__(at), lambda: data.insert(at, rng.choice(b"\r\n :;0a%/"))])()
        out[f"mutant {i} {bytes(data)[:300]!r}"] = talk(bytes(data) + b"\r\n\r\n", half=True)
    json.dump({k: v.decode("latin1") for k, v in out.items()}, open(path, "w"))
    print(len(out), "answers in", path)

def compare(a, b):
    a, b = json.load(open(a)), json.load(open(b)); bad = [k for k in a if a[k] != b.get(k)]
    for k in bad[:40]: print("DIFFERENT", k[:200], "\n  A", repr(a[k][:300]), len(a[k]), "\n  B", repr(b.get(k, "")[:300]), len(b.get(k, "")))
    print(f"{len(a)} compared, {len(bad)} different")
    sys.exit(bool(bad))

record(sys.argv[2]) if sys.argv[1] == "record" else compare(*sys.argv[2:4])
