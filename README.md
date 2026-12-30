# BlooDust

**A web server engine for [Blood](https://github.com/anomalyco/blood). Under load, on pages that ask PostgreSQL something, it
serves about 3.5 times the requests of Blood's own server and client, and 1.05 to 1.4 times those of Rust's axum.** No C, no
`unsafe`.

![Requests per second for one row by key: BlooDust, and two Rust servers, axum and vortex](video/still.jpg)

**Use it if** you write Blood, most of your requests read PostgreSQL, and the database sits on the same machine or a
private network.

**Do not use it if** your database asks for TLS (most managed ones do), if a request must keep a transaction open while it
decides, or if you need something proven: Blood is pre-alpha, its cryptography is not audited, and no visitor has been
served by BlooDust yet.

## Try it

Install [Blood 0.0.28](https://github.com/anomalyco/blood/releases/tag/v0.0.28), then, with a PostgreSQL you can write to:

```sh
git clone https://github.com/Makto94/bloodust && cd bloodust
export DATABASE_URL=postgres://me@127.0.0.1/me
psql "$DATABASE_URL" -f examples/booking/schema.sql
blood run booking.main
```

It is a booking app in one file: free tables, book, cancel. In another terminal:

```sh
curl "localhost:8080/free?day=2027-01-15&hour=19:30"
curl -d '{"seat": 1, "day": "2027-01-15", "hour": "19:30", "name": "Ada"}' localhost:8080/bookings
```

Send the second one again and you get 409: forty at once gave one 201 and thirty-nine 409.

**Working with a coding assistant?** Tell it: *read [AGENTS.md](AGENTS.md), then start from
[examples/booking](examples/booking/main.blood)*.

## How an application looks

Which routes, which statements, one function that asks and one that answers. This is [`examples/clubs`](examples/clubs/main.blood)
without its `main`:

```blood
const HOME: u32 = 1
const CLUB: u32 = 2
const VISIT: u32 = 3

@derive(std.Json)
struct Club { id: i64, name: str, visits: i64 }

layer Clubs: bloodust.App needs { std.sys.Stdio } {
    fn routes(mut b: http.RouterBuilder) fails { http.RouteConflict } {
        b.add(.Get, "/", HOME)?
        bloodust.on(mut b, .Get, "/club/{id}", CLUB)?
        bloodust.on(mut b, .Post, "/club/{id}/visit", VISIT)?
    }
    fn statements() -> Vec<str> {
        ["SELECT id, name, visits FROM club WHERE id = $$1", "UPDATE club SET visits = visits + 1 WHERE id = $$1"]
    }
    fn ask(req: http.Request, mut q: bloodust.Questions) -> bloodust.Next {
        let id = std.num.parse_i64(req.param(0) ?? "") ?? return .Reply(http.Response.status(400))
        // Both leave together and succeed or fail together.
        if req.route_id() == VISIT { q.ask(1, [.Int(id)]) }
        q.ask(0, [.Int(id)])
        .Wait
    }
    fn answer(_call: bloodust.Call, rows: bloodust.Answers, mut _q: bloodust.Questions) -> bloodust.Next {
        let last = rows.parts() - 1
        let .Some(id) = rows.int(last, 0, 0) else { return .Reply(http.Response.status(404)) }
        let club = Club { id, name: rows.text(last, 0, 1) ?? "", visits: rows.int(last, 0, 2) ?? 0 }
        .Reply(http.Response.json(200, club))
    }
    fn failed(_call: bloodust.Call, failure: bloodust.Failure) -> http.Response { bloodust.plain_failure(failure) }
    fn trouble(what: str) { std.sys.Stdio.eprintln("clubs: PostgreSQL: $what") }
    fn inline(_req: http.Request) -> http.Response { http.Response.text(200, "GET /club/1") }
}
```

- **Questions asked together** leave together and succeed or fail together, as one transaction.
- **An answer can ask again**: return `.Wait` from `answer`, and keep what you need with `q.remember`. **That is a new
  transaction: the first round is already saved.** Two writes that belong together go in the same round, or in one statement:
  `WITH c AS (INSERT INTO club ... RETURNING id) INSERT INTO player SELECT id, $$2 FROM c`.
- **Slow queries** can have connections of their own: set `Options.slow_links` and call `q.take_your_time()`.
- **Statements are prepared at start.** A wrong one stops the start with PostgreSQL's reason, not the first visitor.

## Put it in your project

This goes in `package.blood`, with your own name. Then run `blood pkg lock`. Blood wants every permission of a dependency
written down:

```blood
Package {
    name: "clubs"
    entry: "clubs.main"
    caps: [.Clock, .Env, .Fs, .Net, .Process, .Random, .Scheduler, .Stdio]
    deps: [
        Dep {
            name: "bloodust"
            source: .Git { url: "https://github.com/Makto94/bloodust.git", tag: "v0.1.1", path: "bloodust" }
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

## The numbers

Requests per second, same machine, same PostgreSQL 18, 256 connections, two cores for the server and two for PostgreSQL.

**If you write Blood today**, over TCP:

| | BlooDust | Blood's `pkg/http` + `pkg/pg` | |
|---|---|---|---|
| One row by key | **57,684** | 16,533 | 3.5x |
| Fortunes: read, sort, HTML | **57,161** | 13,812 | 4.1x |
| 20 rows, 20 queries, one `Sync` each | **2,948** | 916 | 3.2x |

The Blood server is [ours too](https://github.com/Makto94/blood-vs-rust): 32 threads that wait, 32 connections kept open.
It waits for each answer before the next query, because that is what `pkg/pg` does in ordinary code: in the last row most of the
gain is that BlooDust sends all twenty at once. These are requests under full load. A quiet site gains less: on the real one
below the median answer went from 6.3 to 4.9 ms.

**Against Rust**, over a Unix socket and over TCP. axum is the
[TechEmpower](https://github.com/TechEmpower/FrameworkBenchmarks) entry with tokio-postgres and pipelining:

| | BlooDust | axum | | BlooDust, TCP | axum, TCP | |
|---|---|---|---|---|---|---|
| One row by key | **70,396** | 58,887 | 1.20x | **59,849** | 46,112 | 1.30x |
| Fortunes | **51,540** | 48,882 | 1.05x | **53,666** | 42,111 | 1.27x |
| 20 rows, 20 queries, one `Sync` each | **4,710** | 3,859 | 1.22x | **2,948** | 2,547 | 1.16x |
| 20 rows read and updated, one `Sync` each | **3,032** | 2,126 | 1.43x | **2,100** | 1,659 | 1.27x |

> **Correction, 30 December.** The first version of this page, and our video, said 2x to 3x for the last two rows. BlooDust
> normally sends one `Sync` per request, axum one per query, and TechEmpower asks for one per query: much of that gain was
> the protocol, not the engine. The rows above use [a build that sends as many as axum](bench/one-sync-per-query.sh).

axum's own entry with a pool of 56 connections did 15,159 on the first row over TCP.

[vortex](https://github.com/yp3y5akh0v/vortex) is an io_uring server in Rust written for these tests. Like BlooDust it sends one
`Sync` per request, so here both do:

| Over a Unix socket | BlooDust | vortex | |
|---|---|---|---|
| One row by key | **70,396** | 29,011 | 2.43x |
| Fortunes | **51,540** | 29,171 | 1.77x |
| 20 queries | **8,795** | 6,578 | 1.34x |
| 20 updates | **4,603** | 3,169 | 1.45x |
| `/json`, no database | 90,957 | **102,928** | **vortex wins** |

**Where the gain comes from.** PostgreSQL is the slow half, and it works less when questions arrive together: it wakes
once, reads once and writes once for many of them. BlooDust packs them that way with two connections in all.

**Read these before you quote a number:**

- One shared 6-core virtual server, medians of 5 to 10 rounds of 5 seconds. Rounds differ by up to 30%, so 1.05x is a
  draw. Every round is in [`bench/results`](bench/results).
- The rounds against vortex, and the first two rows against axum, ran just before the last fixes to reconnection. Five short
  rounds before and after those fixes showed no loss of speed.
- With only two cores for PostgreSQL, sparing it matters most. A larger machine may give other ratios: not tried.
- These are not official TechEmpower results. vortex did not start on this kernel, because Ubuntu's 6.8 build checks one
  io_uring call the wrong way round. [`vortex-local.sh`](bench/vortex-local.sh) uses a buffer per connection instead, and
  adds Unix sockets, which help it. It runs with 7 connections per thread: with one, like BlooDust, it did 6,637 on the
  first row.
- Correction, 31 December: we wrote that this kernel refuses that call. It accepts it with a nonzero reserved field. On
  `/json`, vortex with its own shared buffers was not measurably faster than with our patch.

**Why vortex wins `/json`.** Both servers on one core, 8 alternating rounds, processor time for one request:

| | in the kernel | in the server | total |
|---|---|---|---|
| vortex, built without its profile-guided steps | 14.8 µs | 0.3 µs | 15.1 µs |
| BlooDust | 14.9 µs | **3.3 µs** | 18.2 µs |

The network work is the same. The gap is our own code and `pkg/http` around each request. Raw rounds:
[`json-cpu-split.txt`](bench/results/json-cpu-split.txt).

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
The site is private, so its raw data is not here: take this section as our word, not as proof.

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
  If the address does not say `sslmode=disable` and the database is on another machine, it warns at start.
- **A bug in a handler can end the process.** An index out of bounds or an overflow stops the whole server, as in any Blood
  program. Run it under something that restarts it, such as a systemd unit with `Restart=always`.
- **Handlers must not block.** They run on the thread that serves everybody else.
- **After changing the type of a column, restart the application.** Statements are prepared once and keep the parameter
  types they began with. A column you *read* is noticed and prepared again at once. One you *compare or write* is not: the
  route may answer errors (`42883`, `42804`), refuse values that only fit the new type (`int` to `bigint`), or pass them
  through the old one (`date` to `timestamptz`), until the application restarts or its connections are closed.
- If a statement can no longer be prepared after a reconnection, every route answers 503 until it can.
- **It keeps `reactors * (links + slow_links)` connections open.** Leave room for them in `max_connections`.
- **A slow query holds back the ones behind it** on the same connection, up to its timeout. That is the price of
  asking without waiting: use `slow_links`.
- No `COPY`, no `LISTEN`, no transaction that stays open between two rounds.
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
./compare.sh round 1 dust_tcp_uring blood_tcp pool_tcp
./compare.sh checks dust_unix_uring
./compare.sh down
```

It needs Linux x86-64 with 6 cores, root and podman. On a kernel without that Ubuntu bug, also try
vortex without our changes, over TCP (`vortex_7`): that number would be worth knowing. `URL="/queries?q=20"` changes the test. 
`one-sync-per-query.sh` says how to build the variant used against axum. `checks` compares 6,400 answers with the table.

## License

MIT
