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
- **Slow queries** can have connections of their own: set `Options.slow_links` and call `q.take_your_time()`.
- **Statements are prepared at start.** A wrong one stops the start with PostgreSQL's reason, not the first visitor.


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
            source: .Git { url: "https://github.com/Makto94/bloodust.git", tag: "v0.2.0", path: "bloodust" }
            caps: [.Clock, .Env, .Fs, .Net, .Process, .Random, .Scheduler]
        }
        Dep { name: "crypto", source: .Blood }
        Dep { name: "http", source: .Blood, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
        Dep { name: "pg", source: .Blood, caps: [.Clock, .Fs, .Net, .Random] }
        Dep { name: "tls", source: .Blood, caps: [.Fs] }
    ]
    grants: [
        Grant { via: ["http", "schedule"], source: .Blood, caps: [.Clock] }
        Grant { via: ["http", "tls.io"], source: .Blood, caps: [.Fs, .Net] }
    ]
}
```

## Rounds and transactions

- Each round is its own transaction, unless the request calls `q.hold()` or `q.hold_serializable()`: then every round from there on
  is one transaction on a connection of its own (`Options.held_links`), and the response leaves only after PostgreSQL has confirmed
  the `COMMIT`. Return `.Undo(response)` to roll back.
- `App.refused` lets a handler answer a refusal by itself, or ask again: `q.keep` holds the request for it.
- `q.work(name, input)` hands something slow to `App.work` on another thread (`Options.hands`); `App.worked` gets the outcome.
- `App.beside` runs next to the reactors, for chores that repeat.

## What happens when something breaks

Tried with real faults on a real PostgreSQL, while up to 80 clients checked every answer against the table: connections killed,
PostgreSQL restarted, frozen for 4 seconds, a column that changes type under a prepared statement, clients that vanish or send
several requests at once, TLS servers that lie or stop talking. No request got somebody else's answer. The programs are in
[`bench/twins`](../bench/twins).

- While PostgreSQL is away requests get 503, and after `timeout_ms` 504. After a 503 or a 504 a write **may** have happened, except in
  a held transaction that never came to its `COMMIT`.
- **After changing the type of a column, restart the application.** A column you *read* is noticed and prepared again at once. One
  you *compare or write* is not: the route may answer errors (`42883`, `42804`), refuse values that only fit the new type, or pass
  them through the old one, until the application restarts.
- If a statement can no longer be prepared after a reconnection, every route answers 503 until it can.
- The host name of PostgreSQL is resolved once, at start.
- With [`front: .Lean`](../bloodust/front.blood) the HTTP loop is ours and not `pkg/http`'s. It needs Linux with io_uring; where the
  kernel has none the other one runs, and where a container forbids it the server says so and stops.

## How it uses Blood

- It is a `WorkerLane` of Blood's own [`pkg/http`](https://github.com/anomalyco/blood/tree/v0.0.28/pkg/http): the place where requests
  normally leave for a pool of threads. Here they leave for PostgreSQL, on the same thread.
- The wire format, SCRAM and the settings come from `pkg/pg`, TLS from `pkg/tls`. There is no C and no `unsafe`.
- An application is a `service`: your handlers cannot open files or sockets unless their signature says so.
