# BlooDust

**A web framework for [Blood](https://github.com/anomalyco/blood) and PostgreSQL, on an engine that reads from the database
about as fast as Rust's axum in our tests, or a little faster.** Pages, forms, sessions, transactions, migrations and jobs. No C and no `unsafe` of its own.

```blood
/// Reads, decides and writes in one transaction: the last copy goes to one reader, however many ask at once.
fn borrow(mut c: dust.Ctx) -> http.Response fails { dust.Stop } {
    let me = reader(mut c)?
    let id = c.path<i64>("id")?
    c.hold()?
    let shelf = c.one<Shelf>(LOCK, [.Int(id)])?
    if c.one<i64>(LENT, [.Int(id)])? >= shelf.copies { fail dust.stop(409) }
    let _ = c.run(LEND, [.Int(id), .Int(me)])?
    c.later("mail", "reader $me has borrowed ${shelf.title}")
    dust.to("/")
}
```

It reads as if PostgreSQL answered at once. In truth no thread waits: when an answer is not there yet the handler stops, and it
**runs again from its first line** when the answer has come, with the earlier answers in their place. That is safe because a handler
cannot do anything else: one that opens a file, reads the clock or prints **does not compile**.

**Use it if** you write Blood and your application lives on PostgreSQL.

**Do not use it if** you need something proven. Blood is pre-alpha, its bindings to AWS-LC are not audited, and no visitor has been
served by BlooDust yet. There are no WebSockets, no file uploads with `multipart`, and no streaming.

## Try it

Install [Blood 0.0.28](https://github.com/anomalyco/blood/releases/tag/v0.0.28), then, with an empty PostgreSQL database:

```sh
git clone https://github.com/Makto94/bloodust && cd bloodust
export DATABASE_URL=postgres://me@127.0.0.1/me SECRET=$(openssl rand -hex 32)
blood run library.main
```

Open http://localhost:8080. It is a lending library in [one file](examples/library/main.blood) plus
[its SQL](examples/library/sql.blood) and [its tests](examples/library/library_tests.blood): accounts, a page, forms, a transaction,
a job, JSON.

**Working with a coding assistant?** Tell it: *read [AGENTS.md](AGENTS.md), then start from the template*.

## What is in it

| | |
|---|---|
| **Rows** | `@derive(dust.Row)` fills a struct by the names of the columns. `c.one<Book>(SQL, [.Int(id)])?`, `c.maybe`, `c.all`, `c.run` |
| **Fewer trips** | `c.ask` does not wait: what is asked in a row leaves together, in one trip |
| **Transactions** | `c.hold()?` and `c.hold_serializable()?`. A return saves, `fail` undoes, and the visitor gets a yes only after PostgreSQL has confirmed. When two transactions meet, the one that loses starts again by itself |
| **Migrations** | steps written in the program, run at the start or with `your-program migrate`; two servers take turns, and a step that changed after it ran stops the start. `-- alone` is for `CREATE INDEX CONCURRENTLY` |
| **Sessions** | signed cookies: `c.remember("reader", id)`, `c.recall`, `c.tell` for a message on the next page |
| **Passwords** | Argon2id away from the threads that serve; an unknown name takes as long as a wrong password |
| **Forms** | `c.field("title")`, `c.form<T>()?`, `c.query<T>()?`, `c.json<T>()?`. What another site sends is refused |
| **Pages** | Blood's `html"..."`, which escapes what people typed. A strict `Content-Security-Policy` from the start |
| **Jobs** | `c.later("remind", input)`, or `c.later_in(seconds, ..)`, is saved with the transaction: if that is undone the job never was. `r.job("remind")` gives it a handler like that of a page, with questions and transactions. It is tried again when it fails, up to 30 times in about 17 days; then it stays in `dust_job`, and each start says so. One that leaves itself again repeats. Each of its statements has 25 seconds |
| **Work** | `c.work(name, input)?` runs something slow, such as a call to another service, on another thread. Passwords have threads of their own |
| **Limits** | `c.limit("enter $name", 10, 60)?` counts in PostgreSQL, so for all your servers together |
| **Tests** | `dust.Trial` runs a handler without a server and without a database: you say what PostgreSQL answers |
| **Running it** | worker processes that come back after a bug, a health page, a clean stop, logs of what was slow or failed, static files, TLS to PostgreSQL |

## Your own project

Copy the folder [`template`](template): a page, a form, a table and a test. Then run `blood pkg lock && blood run`. Its `package.blood`
is this, because Blood wants every permission of a dependency written down:

```blood
Package {
    name: "notes"
    entry: "notes.main"
    caps: [.Clock, .Env, .Fs, .Net, .Process, .Random, .Scheduler, .Stdio]
    deps: [
        Dep {
            name: "dust"
            source: .Git { url: "https://github.com/Makto94/bloodust.git", tag: "v0.2.3", path: "dust" }
            caps: [.Clock, .Env, .Fs, .Net, .Process, .Random, .Scheduler, .Stdio]
        }
        Dep { name: "crypto", source: .Blood }
        Dep { name: "crypto.awslc", source: .Blood, allow_ffi: true }
        Dep { name: "html", source: .Blood }
        Dep { name: "http", source: .Blood, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
        Dep { name: "tls", source: .Blood, caps: [.Fs] }
        Dep { name: "tls.awslc", source: .Blood, allow_ffi: true, caps: [.Fs, .Random] }
    ]
    grants: [
        Grant { via: ["dust", "bloodust"], source: .Git { url: "https://github.com/Makto94/bloodust.git", path: "bloodust" }, caps: [.Clock, .Env, .Fs, .Net, .Process, .Random, .Scheduler] }
        Grant { via: ["dust", "pg"], source: .Blood, caps: [.Clock, .Fs, .Net, .Random] }
        Grant { via: ["http", "schedule"], source: .Blood, caps: [.Clock] }
        Grant { via: ["http", "tls.io"], source: .Blood, caps: [.Fs, .Net] }
    ]
}
```

To name something of the engine too, such as `bloodust.Options`, replace the first line of `grants` with this one in `deps`:

```blood
Dep { name: "bloodust", source: .Git { url: "https://github.com/Makto94/bloodust.git", tag: "v0.2.3", path: "bloodust" }, caps: [.Clock, .Env, .Fs, .Net, .Process, .Random, .Scheduler] }
```

A whole program is a layer and a `main`:

```blood
layer Notes: dust.Site {
    fn routes(mut r: dust.Routes) {
        r.get("/") { c => try home(mut c) }
        r.health("/up")
    }
    fn statements() -> Vec<str> { ["SELECT count(*) FROM note"] }
    fn migrations() -> Vec<str> { ["CREATE TABLE note (id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, text text NOT NULL)"] }
}

fn home(mut c: dust.Ctx) -> http.Response fails { dust.Stop } {
    http.Response.text(200, "${c.one<i64>("SELECT count(*) FROM note", [])?} notes")
}

fn main() -> u8 {
    provide { std.sys.Host, std.tasks.PoolTasks, crypto.awslc.Sys, crypto.awslc.Live, tls.awslc.Sys, tls.awslc.Live, Notes } { dust.run(dust.Settings {}) }
}
```

Variables: `DATABASE_URL`, `SECRET` (32 characters or more, the same on every server), `PORT` (8080), `HOST` (127.0.0.1; `0.0.0.0` in a
container), `WORKERS` (0). Everything else is in [`dust.Settings`](dust/run.blood) and [`bloodust.Options`](bloodust/engine.blood).

## Cryptography

Your `main` chooses it. The examples and the template take [AWS-LC](https://github.com/aws/aws-lc), a maintained C library, and the
reference Argon2, through Blood's `crypto.awslc` and `tls.awslc`. They do the passwords, the signature of the sessions, the sign-in to
PostgreSQL and TLS to it.

- **The libraries are maintained, the way to them is not proven.** Blood's authors call their bindings early and unaudited.
- **It is C inside your process**, and Blood does not contain it. That is what `allow_ffi: true` says in `package.blood`.
- **The first build downloads the library**, checked by its SHA-256. `blood pkg fetch` does it beforehand. There is none for Alpine (musl),
  Windows on ARM or WebAssembly: use an image with glibc, such as Debian.
- **TLS to PostgreSQL is 1.3 only.** HTTPS for your visitors is the work of the proxy in front.
- **The keys of a TLS connection are not renewed** while it lives. Blood's own TLS does that every 8 million records, `tls.awslc` leaves it to
  the caller, and `tls.io` gives no way to ask for it.
- **Still Blood's own code:** random names and tags of files (BLAKE3), one SHA-256 inside the sign-in to PostgreSQL, the comparison of two signatures, and reading sessions from before 0.2.3.

`provide { crypto.Unaudited, tls.Unaudited, .. }` takes Blood's own cryptography instead, without C. Use it to try things, not for people's data.

**From 0.2.2:** add the two dependencies and change `provide` as above, or nothing changes for TLS and passwords. Saved passwords stay
valid. Sessions are signed in a new way; those of 0.2.2 still hold, until you set `old_sessions: false`. Do that once `session_days`
have passed. 0.2.2 does not read the new ones: if you go back, or run both at once, people may have to sign in again.

**In production**

- Build with `blood build --release -o out/notes`, then `out/notes migrate` and `out/notes`. `blood run` is for trying: it is much slower.
- Put a proxy with HTTPS in front, and let it pass the `Host` header, against which forms are checked, and add the address of the visitor. In nginx:
  `proxy_set_header Host $host; proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`. Whoever reaches the program without the proxy
  can write any address, and pass the limits that count by address.
- Set `WORKERS=2` or more. In Blood a bug such as an index out of bounds ends its process: the others then go on while a new one
  starts. The requests it was serving are cut. Keep a supervisor too, such as systemd with `Restart=always`: when PostgreSQL is away at
  the start, the program ends.
- Leave room in `max_connections`: it keeps `workers × (reactors × (links + slow_links + held_links) + 1)` connections, with `workers` at
  least 1. By default that is 7, and 14 with `WORKERS=2`.
- A process holds 4 transactions at once (`held_links`); the others wait, also those that touch other rows, and get 503 when it takes too long.
  Raise it if yours wait for each other often.
- The user of PostgreSQL that serves need not own the tables: let the owner run `your-program migrate`, and give the other
  `SELECT` on `dust_step`, and `SELECT, INSERT, UPDATE, DELETE` on `dust_hit`, `dust_job` and your own. Connect directly: PgBouncer in its usual configuration refuses it.
- A release: `your-program migrate`, then stop the old one and start the new one. With `share_port` in `bloodust.Options` the new one may start
  first: about one request in a thousand was cut in our trial, those that reached the old one as it closed. A stop answers whoever is waiting, for up to 16 seconds (`drain_ms`), and the log says what it had to cut. Docker kills after 10 seconds: give it `--stop-timeout 20`. A stop begins no other job and lets
  the one at hand end. With workers it is cut 19 seconds after the stop, and done again later; without them the stop waits for it, however long.
- The version before can be started again after a migration, as long as its statements still work.
- A password costs about 50 ms of a processor. One thread checks them, about 20 a second (`sum_hands`): more are 504, for everybody. Limit who enters **and** who joins, by
  address and in all, as the example does.
- `c.work` has one thread too (`hands`): calls of 3 seconds pass one at a time. Work that has begun is finished also when its visitor has had a 504,
  so let the other service refuse the same payment twice.
- A job with a bug ends its process at each try, and the log says its number: `DELETE FROM dust_job WHERE id = ...`.
- For a database on another machine use `sslmode=verify-full`. `prefer`, the default, accepts one without TLS; on this machine it does without.
  Whenever there is TLS the certificate is checked, also with `require`: it must be known to the system or be in `roots_pem` of
  `bloodust.Options`, and the address must hold the name written in it.

## What to know before you choose it

- **A handler starts again for every trip**, so one that asks in a loop does the work of the earlier rounds again. Ask together
  what can go together. After 100 trips it is stopped.
- **A session cannot be taken back** before it expires, `session_days` after the last `c.remember`: the cookie holds it. Whoever needs to sign people out keeps a number in the
  table and compares it. The visitor can read what is inside.
- **A job may be done twice** if the server, or its connection to PostgreSQL, ends in the middle; what it writes in PostgreSQL after `c.hold()?` is not. Each process does one at a time.
- Files under `/static/` are at most 2 MiB each: they are kept in memory. Let the proxy serve larger ones.
- A slow query holds back the ones behind it on the same connection: set `slow_links` and call
  `c.take_your_time()` first.
- After changing the type of a column that you compare or write, restart the application.
- `md5` passwords are refused, and so is a password in clear.
- [What happens when something breaks](docs/engine.md#what-happens-when-something-breaks), tried with real faults.

## How fast

The engine alone, over TCP, same machine and same PostgreSQL 18, 256 connections, two cores each. The raw rounds, the cases it
loses and how to repeat them are in [`docs/numbers.md`](docs/numbers.md).

| Requests per second | BlooDust | axum, tokio-postgres | | Blood's `pkg/http` + `pkg/pg` | |
|---|---|---|---|---|---|
| One row by key | 45,629 | 40,599 | 1.05x, a draw | 13,306 | **3.3x** |
| A page: read, sort, HTML | 28,281 | 21,018 | 1.28x, ahead in 7 rounds of 12 | 9,897 | **2.8x** |

The machine is shared and was noisy, so each ratio is the median of the rounds, not the first number divided by the second. On a page that asks PostgreSQL
nothing, [vortex](https://github.com/yp3y5akh0v/vortex) is faster. `dust` takes 7 to 16 µs more of a processor for each request: between a sixth and a third fewer requests
on the smallest page there is. The [engine](docs/engine.md) can be used by itself.

## License

MIT
