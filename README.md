# BlooDust

A PostgreSQL-native web server engine for [Blood](https://github.com/anomalyco/blood).

One thread per core owns its HTTP connections **and** its PostgreSQL connections. A request that waits for the
database is an entry in a ledger, never a thread, a task or a lock. Everything that arrives in the same turn of the
loop leaves for PostgreSQL in the same packet, and every answer goes back to the oldest request in line.

![BlooDust, axum and vortex](video/still.jpg)

Requests per second, same machine, same PostgreSQL 18, same load of 256 connections, two cores for the server. Both
rivals are Rust: [vortex](https://github.com/yp3y5akh0v/vortex), an io_uring server written for these tests, and the
[TechEmpower](https://github.com/TechEmpower/FrameworkBenchmarks) entry of axum with tokio-postgres.

| Over a Unix socket | BlooDust | axum | vortex | against axum | against vortex |
|---|---|---|---|---|---|
| One row by key | **70,396** | 58,887 | 29,011 | 1.28x | 2.43x |
| Fortunes: read, sort, HTML | **51,540** | 48,882 | 29,171 | 1.08x | 1.73x |
| 20 rows, 20 queries | **8,795** | 4,349 | 6,578 | 1.96x | 1.34x |
| 20 rows read and updated | **4,603** | 2,355 | 3,169 | 1.96x | 1.40x |

| Over TCP | BlooDust | axum | vortex | against axum | against vortex |
|---|---|---|---|---|---|
| One row by key | **59,849** | 46,112 | 24,643 | 1.31x | 2.40x |
| Fortunes | **53,666** | 42,111 | 25,088 | 1.38x | 2.16x |
| 20 queries | **8,334** | 2,689 | 6,178 | 3.14x | 1.35x |
| 20 updates | **4,333** | 1,657 | 3,215 | 2.62x | 1.32x |

**Without a database vortex wins**: on `/json` it answers 102,928 requests per second against our 90,957, with a quarter
less processor time for each. BlooDust is for pages that ask PostgreSQL something.

**Where the gain comes from.** PostgreSQL is the slow half, and it works less when questions arrive together: it wakes
once, reads once and writes once for many of them. BlooDust packs them that way with two connections in all.

**Read these before you quote a number:**

- One shared 6-core virtual server, medians of 10 rounds for the first row and 5 for the others, the order rotated.
  Rounds differ by up to 30%, so 1.08x is close to a draw. Every round is in [`bench/results`](bench/results).
- The `/db`, `/fortunes`, `/queries` and `/updates` rounds ran just before the last fixes to reconnection. Five short
  rounds of one row by key, before and after those fixes, showed no loss of speed.
- With only two cores for PostgreSQL, sparing it matters most. A larger machine may give other ratios: not tried.
- These are not official TechEmpower results. vortex did not start on this kernel, which refuses one io_uring feature:
  [`vortex-local.sh`](bench/vortex-local.sh) replaces it with a buffer per connection, and adds Unix sockets, which
  help it. Without the patch, on another kernel, vortex may be faster.
- For several queries BlooDust and vortex send one `Sync` per request, axum one per query. TechEmpower asks for one
  per query.

## On a real site

We ran it next to the engine that serves the club pages of a live football site, also written in Blood, and asked both
the same thing: 89,377 reads built from the day's real visits, on the live database, read only. **No answer was
different and none failed.** The last 21,019 were asked to a build that differs from this version only in
how it treats one kind of database error. This is its longest run, 17,393 reads:

| | Engine of today | BlooDust |
|---|---|---|
| Processor time per read | 2.6 ms | **1.8 ms** |
| Memory | 6.4 MB | **3.4 MB** |
| Median time | 6.3 ms | 4.9 ms |
| Slowest 1% | 101 ms | 91 ms |

The time to answer is mostly the database's. The engine of today is built with Blood 0.0.23 and BlooDust with 0.0.28, so
part of the saving may come from the compiler. It was a mirror: no visitor has been served by BlooDust yet.

## Use it

You need Blood 0.0.28.

Put this in `package.blood` with your own name, then run `blood pkg lock`. Blood wants every
permission of a dependency written down:

```blood
Package {
    name: "clubs"
    entry: "clubs.main"
    caps: [.Clock, .Env, .Fs, .Net, .Process, .Random, .Scheduler, .Stdio]
    deps: [
        Dep {
            name: "bloodust"
            source: .Git { url: "https://github.com/Makto94/bloodust.git", tag: "v0.1.0", path: "bloodust" }
            caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler]
        }
        Dep { name: "crypto", source: .Blood }
        Dep { name: "http", source: .Blood, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
        Dep { name: "pg", source: .Blood, caps: [.Clock, .Fs, .Net, .Random] }
    ]
    grants: [
        Grant { via: ["bloodust", "http", "schedule"], source: .Blood, caps: [.Clock] }
        Grant { via: ["bloodust", "http", "tls"], source: .Blood, caps: [.Fs] }
        Grant { via: ["bloodust", "http", "tls.io"], source: .Blood, caps: [.Fs, .Net] }
    ]
}
```

An application says which routes it has and which statements it uses. Each request is one function that asks, and one
that answers:

```blood
layer Clubs: bloodust.App {
    fn routes(mut b: http.RouterBuilder) fails { http.RouteConflict } {
        bloodust.on(mut b, .Get, "/club/{id}", CLUB)?
    }
    fn statements() -> Vec<str> { ["SELECT id, name, visits FROM club WHERE id = $$1"] }

    fn ask(req: http.Request, mut q: bloodust.Questions) -> bloodust.Next {
        let id = std.num.parse_i64(req.param(0) ?? "") ?? return .Reply(http.Response.status(400))
        q.ask(0, [.Int(id)])
        .Wait
    }
    fn answer(_call: bloodust.Call, rows: bloodust.Answers, mut _q: bloodust.Questions) -> bloodust.Next {
        let .Some(id) = rows.int(0, 0, 0) else { return .Reply(http.Response.status(404)) }
        .Reply(http.Response.json(200, Club { id, name: rows.text(0, 0, 1) ?? "", visits: rows.int(0, 0, 2) ?? 0 }))
    }
    fn failed(_call: bloodust.Call, failure: bloodust.Failure) -> http.Response { bloodust.plain_failure(failure) }
    fn inline(_req: http.Request) -> http.Response { http.Response.status(404) }
}
```

The whole program, with a write, is [`examples/clubs`](examples/clubs/main.blood):

```sh
git clone https://github.com/Makto94/bloodust && cd bloodust
psql -c "CREATE TABLE club (id int PRIMARY KEY, name text NOT NULL, visits int NOT NULL DEFAULT 0)" \
     -c "INSERT INTO club VALUES (1, 'Napoli')"
DATABASE_URL=postgres://me@127.0.0.1/me blood run clubs.main
curl localhost:8080/club/1
```

- **Several questions in one request** leave together and succeed or fail together, as one implicit transaction.
- **An answer can ask again**: return `.Wait` from `answer`, and keep what you need with `q.remember`.
- **Slow queries** can have connections of their own: set `Options.slow_links` and call `q.take_your_time()`.
- **Statements are prepared at start.** A wrong one stops the start with PostgreSQL's reason, not the first visitor.

## How it uses Blood

- It is a `WorkerLane` of Blood's own [`pkg/http`](https://github.com/anomalyco/blood/tree/v0.0.28/pkg/http): the
  place where requests normally leave for a pool of threads. Here they leave for PostgreSQL, on the same thread.
- The wire format, SCRAM and the settings come from `pkg/pg`. There is no C and no `unsafe`.
- An application is a `service`: your handlers cannot open files or sockets unless their signature says so.
- On Linux `pkg/http` uses io_uring when the kernel and the container allow it, and epoll otherwise.

## When something breaks

Tried with real faults on a real PostgreSQL, while up to 80 clients checked every answer against the table: connections
killed, PostgreSQL restarted, PostgreSQL frozen for 4 seconds, a column that changes type under a prepared
statement, clients that vanish or send several requests at once. No request ever got somebody else's answer, and the
process never had to restart. While PostgreSQL is away requests get 503, and after `timeout_ms` 504.

## What it does not do

- **No TLS to PostgreSQL.** Keep the database on the same machine or a private network. `md5` passwords are refused.
- **Handlers must not block.** They run on the thread that serves everybody else.
- **After changing the type of a column, restart the application.** Statements are prepared once and keep the parameter
  types they began with. A column you *read* is noticed and prepared again at once. One you *compare or write* is not: the
  route may answer errors (`42883`, `42804`), refuse values that only fit the new type (`int` to `bigint`), or pass them
  through the old one (`date` to `timestamptz`), until the application restarts or its connections are closed.
- If a statement can no longer be prepared after a reconnection, every route answers 503 until it can.
- **It keeps `reactors * (links + slow_links)` connections open.** Leave room for them in `max_connections`.
- **A slow query holds back the ones behind it** on the same connection, up to its timeout. That is the price of
  asking without waiting: use `slow_links`.
- No `COPY`, no `LISTEN`, no transaction that stays open between two questions.
- The host name of PostgreSQL is resolved once, at start.
- Blood is pre-alpha and its cryptography is not audited. So is this.

## Measure it yourself

```sh
git clone https://github.com/Makto94/blood-vs-rust && (cd blood-vs-rust && WORK=$PWD/work bash run/setup.sh)
export RIVALS=$PWD/blood-vs-rust/work
git clone https://github.com/Makto94/bloodust && git clone https://github.com/yp3y5akh0v/vortex
(cd vortex && git checkout -q 6b5395534b6f6daac5e01d497bc4433b8d7809bd && bash ../bloodust/bench/vortex-local.sh &&
  podman build -t localhost/vortex:local -f vortex.dockerfile .)
cd bloodust/bench
./compare.sh up && ./compare.sh build
./compare.sh round 1 dust_unix_uring vortex_unix_7 axum_unix
./compare.sh checks dust_unix_uring
./compare.sh down
```

It needs Linux x86-64 with 6 cores, root and podman. On a kernel that accepts `IORING_REGISTER_PBUF_RING`, also try
vortex without our changes, over TCP (`vortex_7`): that number would be worth knowing. `URL="/queries?q=20"` changes the test. `checks` compares 6,400 answers with the table.

## License

MIT
