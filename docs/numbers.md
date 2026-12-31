# The numbers

These are of the engine alone, at version 0.1.1, before TLS, held transactions and workers were added. No round has been run again
since. The framework costs something on top: see the end of this page.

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
> the protocol, not the engine. The rows above use [a build that sends as many as axum](../bench/one-sync-per-query.sh).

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
  draw. Every round is in [`bench/results`](../bench/results).
- The rounds against vortex, and the first two rows against axum, ran just before the last fixes to reconnection. Five short
  rounds before and after those fixes showed no loss of speed.
- With only two cores for PostgreSQL, sparing it matters most. A larger machine may give other ratios: not tried.
- These are not official TechEmpower results. vortex did not start on this kernel, because Ubuntu's 6.8 build checks one
  io_uring call the wrong way round. [`vortex-local.sh`](../bench/vortex-local.sh) uses a buffer per connection instead, and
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
[`json-cpu-split.txt`](../bench/results/json-cpu-split.txt).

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

## What `dust` costs

One row by key, one connection of `wrk` for 64 clients, everything on two shared cores: the engine alone answered about 24,000
requests per second, a `dust` handler about 16,000. For that it runs the handler twice, keeps the request, and adds the
session, the security headers and a random seed.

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
