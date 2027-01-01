# The numbers

Version 0.2.0, 31 December 2026; 0.2.1, 0.2.2 and 0.2.3 were not measured again. These numbers were taken with Blood's own cryptography, not with AWS-LC. **In short:** when a page reads from PostgreSQL, BlooDust is about 3 times as fast as Blood's own server
and client, level with Rust's axum or somewhat faster, and 1.3 to 2.9 times as fast as vortex. When a page asks PostgreSQL
nothing, vortex wins.

**The machine was noisy.** It is one shared virtual server with 6 cores, and that day a server that never changes gave between 17,000 and
103,000 answers per second from one round to another. So each ratio below is taken inside a round, where the servers run one
after the other, and is the median of 5 to 16 rounds. It is not the first column divided by the second. **Below 1.1x, read a draw.** No round was
left out, and none had an error: [`rounds-0.2.0.txt`](../bench/results/rounds-0.2.0.txt),
[`summary-0.2.0.txt`](../bench/results/summary-0.2.0.txt), with the smallest and the largest ratio of each pair.

Requests per second, same machine, same PostgreSQL 18, 256 connections, two cores for the server and two for PostgreSQL. "Lean" is BlooDust
with `front: .Lean`, its own HTTP loop on io_uring; without it, the loop is the one of `pkg/http`.

**If you write Blood today**, over TCP:

| | BlooDust | Blood's `pkg/http` + `pkg/pg` | | Lean | |
|---|---|---|---|---|---|
| One row by key | 45,629 | 13,306 | **3.3x** | 44,631 | 3.2x |
| Fortunes: read, sort, HTML | 28,281 | 9,897 | **2.8x** | 36,784 | 3.6x |
| 20 rows, 20 queries, one `Sync` each | 3,012 | 775 | **3.7x** | 2,950 | 3.7x |

The Blood server is [ours too](https://github.com/Makto94/blood-vs-rust): 32 threads that wait, 32 connections kept open.
It waits for each answer before the next query, because that is what `pkg/pg` does in ordinary code: in the last row most of the
gain is that BlooDust sends all twenty at once. These are requests under full load: a quiet site gains less.

**Against axum**, the [TechEmpower](https://github.com/TechEmpower/FrameworkBenchmarks) entry with tokio-postgres and pipelining. In the
last two rows both send one `Sync` per query, as TechEmpower asks: for that BlooDust is
[a build of its own](../bench/one-sync-per-query.sh), because normally it sends one per request.

| Over TCP | BlooDust | axum | | Lean | |
|---|---|---|---|---|---|
| One row by key | 45,629 | 40,599 | 1.05x | 44,631 | 1.06x |
| Fortunes | 28,281 | 21,018 | 1.28x | 36,784 | 1.51x |
| 20 rows, 20 queries | 3,012 | 2,371 | **1.20x** | 2,950 | 1.20x |
| 20 rows read and updated | 2,081 | 1,563 | 1.36x | 2,048 | 1.31x |

Two of these say less than they seem to. **Fortunes over TCP** went from 0.55x to 3.03x, and BlooDust won 7 rounds of 12: over a Unix socket it is a
draw. **The updates are not the same work**: BlooDust sends the `UPDATE` together with the reads, without waiting for them; axum waits for
the rows and then writes. That saves a trip; how much of the difference it makes was not measured.

| Over a Unix socket | BlooDust | axum | | Lean | |
|---|---|---|---|---|---|
| One row by key | 50,942 | 53,052 | 1.08x | 60,458 | 1.21x |
| Fortunes | 34,240 | 29,069 | 1.09x | 38,593 | 1.35x |
| 20 rows, 20 queries | 4,187 | 4,101 | 1.09x | 4,552 | 1.11x |
| 20 rows read and updated | 2,928 | 2,160 | 1.24x | 2,555 | 1.19x |

**Against vortex**, an io_uring server in Rust [written for these tests](https://github.com/yp3y5akh0v/vortex). Like BlooDust it sends one
`Sync` per request, so here both do:

| Over a Unix socket | BlooDust | vortex | | Lean | |
|---|---|---|---|---|---|
| One row by key | 50,942 | 20,958 | **2.4x** | 60,458 | 2.9x |
| Fortunes | 34,240 | 14,073 | **2.2x** | 38,593 | 2.8x |
| 20 queries | 8,374 | 5,220 | **1.5x** | 7,564 | 1.5x |
| 20 updates | 4,260 | 3,196 | **1.3x** | 4,219 | 1.4x |
| `/json`, no database | 73,330 | 92,979 | 0.80x, **vortex wins** | 69,315 | 0.79x |

vortex did not start on this kernel without [a change of ours](../bench/vortex-local.sh), explained with
[the numbers of 0.1.1](numbers-0.1.1.md). It runs with 7 connections per thread: with one, like BlooDust, it was slower.

**Where the gain comes from.** PostgreSQL is the slow half, and it works less when questions arrive together: it wakes
once, reads once and writes once for many of them. BlooDust packs them that way with two connections in all. With only two cores for
PostgreSQL, sparing it matters most: a larger machine may give other ratios, not tried. These are not official TechEmpower results.

## Did 0.2.0 become slower, and is `.Lean` worth it?

Processor time for one request, 8 to 10 alternating rounds over a Unix socket. It moves less than requests per second when the
neighbours are busy. Raw: [`cpu-0.2.0.txt`](../bench/results/cpu-0.2.0.txt).

| | 0.1.1 | 0.2.0 | 0.2.0 Lean | vortex |
|---|---|---|---|---|
| `/json`, one core | 21.7 µs | 20.9 µs | **19.3 µs** | |
| One row, one core | 33.9 µs | 35.7 µs | **29.4 µs** | |
| Fortunes, one core | 38.1 µs | 40.9 µs | **32.8 µs** | 43.7 µs |
| `/json`, two cores | 23.4 µs | 23.0 µs | 26.8 µs | **18.4 µs** |
| One row, two cores | 28.0 µs | 30.4 µs | **26.0 µs** | |

So with one core vortex is close on Fortunes, not 2.2 times slower as in the table above with two. And in requests per second 0.2.0 was behind 0.1.1 on `/json`
in all 7 rounds, 0.93 times as fast, and 0.85 with Lean: there the two measures disagree.

None of these runs used TLS, held transactions or workers: having them in the engine costs the standard loop up to about a tenth when a page reads. Using
TLS costs more: in a smaller trial of ours, about twice the processor time of the server for each request (its data is not published). `.Lean` gives that back and more when a page
reads from PostgreSQL. On `/json` with two cores it did not help. It is newer and has served less: try it with your own load.

## On a real site

We ran it next to the engine that serves the club pages of a live football site, also written in Blood, and asked both
the same thing: 89,377 reads built from the day's real visits, on the live database, read only. **No answer was
different and none failed.** The last 21,019 were asked to a build that differs from version 0.1.1 only in
how it treats one kind of database error. This is its longest run, 17,393 reads:

| | Engine of today | BlooDust |
|---|---|---|
| Processor time per read | 2.6 ms | **1.8 ms** |
| Memory | 6.4 MB | **3.4 MB** |
| Median time | 6.3 ms | 4.9 ms |
| Slowest 1% | 101 ms | 91 ms |

**Again with 0.2.2**, on 31 December: 20,631 reads, none different, none failed. In the longer run, 18,346 reads, BlooDust used 26% less
processor time (1.8 ms a read against 2.4) and 4.0 MB against 5.5; the median was 4.8 ms against 5.9, the slowest 1% 86 ms against 77.

The time to answer is mostly the database's. The engine of today is built with Blood 0.0.23 and BlooDust with 0.0.28, so
part of the saving may come from the compiler. It was a mirror: no visitor has been served by BlooDust yet.
The site is private, so its raw data is not here: take this section as our word, not as proof.

## What `dust` costs

One row by key over TCP, the same question to the engine alone and through [a handler of the framework](../bench/cost/main.blood). It runs the handler
twice, keeps the request, and adds the session, the security headers and a random seed: between **7 and 16 µs** of processor time for each request in three cases of four. In the
fourth, the lean loop with two cores, the framework came out faster than the engine alone (52,697 against 45,332): that is the noise of the machine, not a gain. With two cores that was
41,968 requests per second against 49,412, a sixth less. With one core and the lean loop, where the engine costs least, 20,798 against 31,429, a third less.
Raw: [`framework-cost.txt`](../bench/results/framework-cost.txt), [`cpu-0.2.0.txt`](../bench/results/cpu-0.2.0.txt).

## Measure it yourself

```sh
git clone https://github.com/Makto94/blood-vs-rust && (cd blood-vs-rust && WORK=$PWD/work bash run/setup.sh)
export RIVALS=$PWD/blood-vs-rust/work
git clone https://github.com/Makto94/bloodust && git clone https://github.com/yp3y5akh0v/vortex
(cd vortex && git checkout -q 6b5395534b6f6daac5e01d497bc4433b8d7809bd && bash ../bloodust/bench/vortex-local.sh &&
  podman build -t localhost/vortex:local -f vortex.dockerfile .)
cd bloodust/bench
./compare.sh up && ./compare.sh build
./compare.sh round 1 json dust_unix_uring lean_unix_uring vortex_unix_7 axum_unix
./compare.sh round 1 dust_tcp_uring lean_tcp_uring axum_tcp blood_tcp
./compare.sh checks dust_unix_uring
PROGRAM=cost OUT=cost ./compare.sh build && URL="/db?id=4321" ./compare.sh round 1 dust_tcp_uring cost_tcp
./compare.sh down
```

It needs Linux x86-64 with 6 cores, root and podman. On a kernel without that Ubuntu bug, also try
vortex without our changes, over TCP (`vortex_7`): that number would be worth knowing. `URL="/queries?q=20"` changes the test.
`one-sync-per-query.sh` says how to build the variant used against axum. `checks` compares 6,400 answers with the table.
Save the lines of the rounds in a file: `python3 run/summary.py FILE` gives the medians and the ratios.
