# The engine alone

`bloodust` is what `dust` runs on. Use it by itself when you want every microsecond, or a shape that `dust` does not have: a
request is then a few small functions, and you keep what must survive between them.

## How it looks

Which routes, which statements, one function that asks and one that answers. This is [`examples/clubs`](../examples/clubs/main.blood)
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
- **Slow queries** can have connections of their own: set `Options.slow_links` and call `q.take_your_time()`. With `Options.quick_ms` a round that called `q.hurry()` is stopped
  when a statement takes longer: `App.refused` finds `q.was_cut()` true, nothing of that round was saved, and it can ask the same with `q.take_your_time()`. `dust` does it
  [for every GET](production.md#slow-pages-beside-the-quick-ones).
- **Statements are prepared at start.** A wrong one stops the start with PostgreSQL's reason, not the first visitor. A missing permission does not: PostgreSQL looks at it
  when the statement runs.


## Its `package.blood`

Then run `blood pkg lock`.

```blood
Package {
    name: "clubs"
    entry: "clubs.main"
    caps: [.Clock, .Env, .Fs, .Net, .Process, .Random, .Scheduler, .Stdio]
    deps: [
        Dep {
            name: "bloodust"
            source: .Git { url: "https://github.com/Makto94/bloodust.git", tag: "v0.2.6", path: "bloodust" }
            caps: [.Clock, .Env, .Fs, .Net, .Process, .Random, .Scheduler]
        }
        Dep { name: "crypto", source: .Blood }
        Dep { name: "crypto.awslc", source: .Blood, allow_ffi: true, caps: [.Random] }
        Dep { name: "http", source: .Blood, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
        Dep { name: "pg", source: .Blood, caps: [.Clock, .Fs, .Net, .Random] }
        Dep { name: "tls", source: .Blood, caps: [.Fs] }
        Dep { name: "tls.awslc", source: .Blood, allow_ffi: true, caps: [.Fs, .Random] }
    ]
    grants: [
        Grant { via: ["http", "schedule"], source: .Blood, caps: [.Clock] }
        Grant { via: ["http", "tls.io"], source: .Blood, caps: [.Fs, .Net] }
    ]
}
```

## Rounds and transactions

- Each round is its own transaction, unless the request calls `q.hold()` or `q.hold_serializable()`: then every round from there on
  is one transaction on a connection of its own, and the response leaves only after PostgreSQL has confirmed the `COMMIT`. Return
  `.Undo(response)` to roll back. `Options.held_links` (4) says how many transactions one reactor has open at once; the others wait. PostgreSQL ends one
  that hears nothing for a minute, so a network that dies does not leave rows locked.
  `pay` in [`bench/twins/main.blood`](../bench/twins/main.blood) reads two accounts, decides, and moves money between them.
- When two transactions meet, PostgreSQL ends one (`40001`, `40P01`): the visitor gets 503 and nothing was written. The engine does not
  try again by itself, `dust` does. Under heavy contention that can be half of them: write `App.refused`, or lock with `FOR UPDATE`.
- `App.refused` lets a handler answer a refusal by itself, or ask again: `q.keep` holds the request for it.
- `q.work(name, input)` hands something slow to `App.work` on another thread (`Options.hands`, 1); `App.worked` gets the outcome. `q.reckon`
  is the same for what keeps a processor busy, on threads of its own (`Options.sum_hands`, 1): a slow service must not stop the passwords.
- `App.beside` runs next to the reactors, for chores that repeat; a stop cancels it. `App.chores` is for what must not be cut half way: nothing
  cancels it, and it learns that a stop has begun.
- `App.unserved` is the answer to a request that no route takes (404, 405).
- `App.trouble` gets a line for each request that failed because of a mistake, a missing table or a limit of time. Those lost with a connection, or sent away because too many were waiting or PostgreSQL was
  away, are one line a second for each reason, with how many they were and the route of the first.
  Values that PostgreSQL refused (400, 409) are the visitor's business and are not told.

## Trying it without a server

`bloodust.request_of(router, "GET /club/1 HTTP/1.1\r\nhost: x\r\n\r\n")` makes a request, `Questions.new(..)` takes what PostgreSQL would say of
your statements, and after `App.ask` `q.mistake()` tells what is wrong with a question: an index that does not exist, a wrong number of
values. Whether the SQL is right only PostgreSQL knows, and it says so at the start.

## What happens when something breaks

Tried with real faults on a real PostgreSQL, while up to 80 clients checked every answer against the table: connections killed,
PostgreSQL restarted, frozen for 4 seconds, a column that changes type under a prepared statement, clients that vanish or send
several requests at once, TLS servers that lie or stop talking. No request got somebody else's answer. The programs are in
[`bench/twins`](../bench/twins).

- When PostgreSQL goes away, what was already sent to it gets 503. Who comes next waits up to 3 seconds for it to come back, or `timeout_ms`
  if that is less, so a restart is a slower page and not an error; past that, requests get 503 at once while it refuses connections, or 504 if it accepts them and says
  nothing. Nothing is ever sent twice. **A write that waits is done even if its client has left**: who gives up and tries again may write twice,
  unless a unique key forbids it. After `timeout_ms` a request gets 504; those behind it on the same connection go on, until the
  line is a whole `timeout_ms` behind: then the connection is closed and begun again, or PostgreSQL would work for people who left. After a 503 or a 504 a write **may** have happened, except in
  a held transaction that never came to its `COMMIT`.
- **After changing the type of a column, restart the application.** A column you *read* is noticed: the
  first request on each connection gets 500, and the next ones work. One you *compare or write* is not: the route may answer errors (`42883`, `42804`), refuse values that only fit the new type, or pass
  them through the old one, until the application restarts. While the connections begin again, other requests may get 503 too.
- A table locked for longer than `timeout_ms`, as by a long `ALTER TABLE`, can stop the pages that do not use it too: set `lock_timeout` in your migrations. A connection that
  opens meanwhile waits for it as well, because it prepares every statement; `statement_timeout` ends that, and the log says which statement waited.
- A request over the limits of `Options.http` (8 KiB of head in 32 lines, 1 MiB of body) gets 431, 414 or 413 from `pkg/http`, before the application: only the lean front counts them
  in `App.trouble`.
- A connection to another machine that rested for a minute is opened again before it is used, because a firewall may have forgotten it.
- An answer must leave within 30 seconds (`Options.http.write_ms`): who downloads more slowly gets it cut. A proxy in front takes it at once.
- If a statement can no longer be prepared after a reconnection, every route answers 503 until it can.
- The host name of PostgreSQL is resolved once, at start.
- **Connect to PostgreSQL directly, not through PgBouncer.** Its usual configuration refuses the `statement_timeout` that is sent at the
  start, and one told to ignore it leaves slow queries running after their 504.
- A stop waits for the requests being answered, `drain_ms` (16 seconds) at most, and 5 seconds for clients that send or read slowly while no request is at work. Keep it above `work_ms` and `timeout_ms` together, and
  above `slow_timeout_ms` if you use slow links, or a stop cuts requests whose work or write is done. The log names the routes it cut.
  With workers the last one is ended 3 seconds later. Whoever stops the program must wait longer than that: Docker waits 10 seconds.
- A second copy of the program on the same port does not start. For a release set `Options.share_port`, start the new one and then stop
  the old one: about one request in a thousand was cut in our trial, those that reached the old one as it closed.
- With [`front: .Lean`](../bloodust/front.blood) the HTTP loop is ours and not `pkg/http`'s. It needs Linux with io_uring; where the
  kernel has none the other one runs, and where a container forbids it the server says so and stops.

## How it uses Blood

- It is a `WorkerLane` of Blood's own [`pkg/http`](https://github.com/anomalyco/blood/tree/v0.0.30/pkg/http): the place where requests
  normally leave for a pool of threads. Here they leave for PostgreSQL, on the same thread.
- The wire format, SCRAM and the settings come from `pkg/pg`, TLS from what you `provide`: `tls.awslc`, or Blood's own `tls.Unaudited`. The engine itself has no C and no `unsafe`; AWS-LC is C.
- An application is a `service`: your handlers cannot open files or sockets unless their signature says so.
