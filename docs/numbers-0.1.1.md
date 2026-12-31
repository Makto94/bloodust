# The numbers of version 0.1.1

Measured on 30 December 2026, on a quieter day of the same server. Today's are in [numbers.md](numbers.md).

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
