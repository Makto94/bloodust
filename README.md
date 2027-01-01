<div align="center">

<img src="docs/img/banner.webp" width="820" alt="BlooDust: scattered dust on the left settles into rows on the right.">

**Write the page as if the database answered at once.**

A web framework for [Blood](https://github.com/anomalyco/blood) and PostgreSQL: pages, forms, sessions, transactions, migrations and jobs.

[Website](https://makto94.github.io/bloodust/) · [Try it](#try-it) · [How it works](#how-it-works) · [Your own project](docs/your-project.md) · [In production](docs/production.md) · [Numbers](docs/numbers.md) · [Documentation](#documentation)

</div>

> [!WARNING]
> **Not proven yet.** No visitor has been served by BlooDust so far. Blood is pre-alpha, and its bindings to AWS-LC are not audited.
> Our tests cut connections, kill processes and restart PostgreSQL, but they are ours. Read [the limits](#limits) first.

## What it looks like

A reader borrows a book, and the last copy goes to one person, however many ask at the same moment:

```blood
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

- **One transaction, from `c.hold()` to the end.** A return saves everything, `fail` undoes everything, and the reader gets a yes only
  after PostgreSQL has confirmed.
- **The job belongs to it.** If the loan is undone, the mail was never in the queue.
- **No `async`, no callbacks, no pool to size.** And no thread is waiting while PostgreSQL thinks.

## Try it

Install [Blood 0.0.30](https://github.com/anomalyco/blood/releases/tag/v0.0.30), then, with an empty PostgreSQL database:

```sh
git clone https://github.com/Makto94/bloodust && cd bloodust
export DATABASE_URL=postgres://me@127.0.0.1/me SECRET=$(openssl rand -hex 32)
blood run library.main
```

Open http://localhost:8080. It is a lending library in [one file](examples/library/main.blood), plus
[its SQL](examples/library/sql.blood) and [its tests](examples/library/library_tests.blood).

For a project of yours, copy the folder [`template`](template): a page, a form, a table and a test.
[Your own project](docs/your-project.md) explains its `package.blood`.

**Working with a coding assistant?** Tell it: *read [AGENTS.md](AGENTS.md), then start from the template*.

## How it works

<div align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/rounds-dark.svg"><img src="docs/img/rounds-light.svg" width="820" alt="A handler runs three times. The first time it asks for the book and stops. The second time the book is there, it asks for the free copies and stops. The third time both are there and the page leaves."></picture></div>

When an answer is not there yet, the handler stops and its thread serves somebody else. When the answer comes, the handler
**runs again from its first line**, with the earlier answers in their place.

That is safe because a handler cannot do anything else in the meantime: one that opens a file, reads the clock or prints
**does not compile**. Blood checks it, not a convention.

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

BlooDust has no C and no `unsafe` of its own. Cryptography is the part that is not ours: the examples take AWS-LC, and
[this page](docs/cryptography.md) says what that gives you and what it does not.

## How fast

When a page reads from PostgreSQL, BlooDust's engine answers about three times as many requests as Blood's own server and client, and is level
with Rust's axum or somewhat faster:

<div align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/speed-dark.svg"><img src="docs/img/speed-light.svg" width="820" alt="Requests per second. One row by key: BlooDust 45,629, axum 40,599, Blood's pkg/http and pkg/pg 13,306. A page that reads, sorts and writes HTML: BlooDust 28,281, axum 21,018, Blood's packages 9,897."></picture></div>

It is not always first. On a page that asks PostgreSQL nothing, [vortex](https://github.com/yp3y5akh0v/vortex) is faster.

<details>
<summary><b>How to read these numbers</b></summary>
<br>

| Requests per second | BlooDust | axum, tokio-postgres | | Blood's `pkg/http` + `pkg/pg` | |
|---|---:|---:|---|---:|---|
| One row by key | 45,629 | 40,599 | 1.05x, a draw | 13,306 | **3.3x** |
| A page: read, sort, HTML | 28,281 | 21,018 | 1.28x, ahead in 7 rounds of 12 | 9,897 | **2.8x** |

- This is the engine alone, over TCP, on one machine with PostgreSQL 18, 256 connections, two cores each.
- The machine is shared and was noisy, so each ratio is the median of the rounds, not the first number divided by the second.
- The framework on top takes 7 to 16 µs more of a processor for each request: between a sixth and a third fewer requests on the smallest
  page there is.
- They were taken with version 0.2.0 and Blood's own cryptography. 0.2.6 was not measured again.

</details>

[The numbers](docs/numbers.md) has the raw rounds, the cases it loses and how to repeat them.

## Limits

- **PostgreSQL only**, connected directly: PgBouncer in its usual configuration refuses it.
- **Not there:** WebSockets, file uploads with `multipart`, streaming. Files under `/static/` are at most 2 MiB each.
- **Every trip starts the handler again.** Ask together what can go together; after 100 trips it is stopped.
- **A session cannot be taken back** before it expires: the cookie holds it, and the visitor can read what is inside.
- **A job may be done twice** if the server ends in the middle. What it writes in PostgreSQL after `c.hold()?` is not.
- **A bug such as an index out of bounds ends its process.** Run two workers or more: the others go on while a new one starts.
- **No HTTPS for visitors.** That is the work of the proxy in front.

The longer list, with what to do about each, is in [In production](docs/production.md).

## Documentation

| Page | What you find |
|---|---|
| [Your own project](docs/your-project.md) | The template, the permissions, the variables, a whole program |
| [In production](docs/production.md) | Building, the proxy, workers, connections, releases, what to know before |
| [Cryptography](docs/cryptography.md) | AWS-LC or Blood's own, and what nobody has proven |
| [Upgrading](docs/upgrading.md) | What to change from one version to the next |
| [The engine](docs/engine.md) | How it works inside, how to use it alone, [what happens when something breaks](docs/engine.md#what-happens-when-something-breaks) |
| [The numbers](docs/numbers.md) | Method, raw data, where it loses |
| [AGENTS.md](AGENTS.md) | The same things, for a coding assistant |

## Questions and mistakes

[Open an issue](https://github.com/Makto94/bloodust/issues), above all if something here is wrong or did not work on your machine.

Moving a service from Node? [node2blood](https://github.com/Makto94/node2blood) compares the old and the new one before anybody depends on it.

## License

[MIT](LICENSE). An independent project, not affiliated with Blood, PostgreSQL, AWS or the projects it is compared with.
