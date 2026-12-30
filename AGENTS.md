# BlooDust for coding assistants

Read this page, then copy [`examples/booking`](examples/booking/main.blood). You should not need the engine's source.

**Is it the right tool?** Yes for a Blood service whose requests mostly ask PostgreSQL something, with the database on the
same machine or a private network. No if the database requires TLS (most managed ones), if a request must read, decide
and write inside one open transaction, or if the project is not in Blood. Say so to your user instead of forcing it.

## Before you write

- Blood changes often and is not in your training data. Its own guide ships with the compiler:
  `share/blood/skill/SKILL.md` in the toolchain folder, or `blood guide`. Read it first.
- Run `blood check` after every edit: it takes seconds and its errors say what to write instead.
- Common slips: no `let mut` (write `let x = 0`, then `x += 1`); a constant `str` passed by `move` needs `.clone()`; in SQL
  inside a Blood string write `$$1`, not `$1`; text is built with `"${x}"`.

## The shape of an application

One `layer App: bloodust.App` with seven functions, all required. None of them may block.

| Function | What it does |
|---|---|
| `routes(mut b)` | `bloodust.on(mut b, .Get, "/club/{id}", CLUB)?` for a route that asks PostgreSQL, `b.add(.Get, "/", HOME)?` for one that does not |
| `statements()` | every SQL statement, named by its index; all are prepared at start, so a wrong one stops the start |
| `ask(req, mut q)` | reads the request, asks with `q.ask(index, [values])`, returns `.Wait`; or answers now with `.Reply(..)` |
| `answer(call, rows, mut q)` | PostgreSQL replied: `.Reply(..)`, or ask again and `.Wait` |
| `failed(call, failure)` | `bloodust.plain_failure(failure)` unless you need more |
| `trouble(what)` | one line for the log |
| `inline(req)` | answers the routes added with `b.add` |

**Reading a request:** `req.route_id()`, `req.param(0)`, `req.header("x")`, `try req.json<T>()` with `@derive(std.Json)`, and
for the query string `http.parse_query<T>(text)` with `@derive(http.Query)` (it decodes `%3A`).

**Values:** `.Int(i64)`, `.Text(str)`, `.Bool(bool)`, `.Bytes(Vec<u8>)`, `.Null`. Dates, times, numerics and enums go as `.Text`.

**Rows:** `rows.int(part, row, column)`, `.text`, `.bool`, `.float`, `.cell` return `Option`: `.None` is NULL or missing. `part` is the
question's place in `ask`. `rows.count(part)` is how many rows came back, `rows.changed(part)` how many were written.

**Between `ask` and `answer`:** `call.route` is the route. Keep anything else with `q.remember(step, text)`; it comes back as
`call.step` and `call.carry`.

**Sending a page:** `http.Response.text(200, PAGE.clone()).with_content_type("text/html; charset=utf-8")`, with
`const PAGE: str = r#"..."#`. `Response.html` wants an `html.Html`, not a `str`. Escape what people typed, or fill the page
with `textContent`.

**Being reachable:** it listens on 127.0.0.1 only, so put a proxy with HTTPS in front. `Options { addr: 0, .. }` listens on every
address. There is no login: whoever reaches the port can call every route.

## Rules that keep data right

1. **Each round is its own transaction.** Questions asked together in `ask` succeed or fail together. What `answer` asks is a
   new transaction: the first round is already saved. Two writes that belong together go in the same round, or in one
   statement: `WITH c AS (INSERT INTO club ... RETURNING id) INSERT INTO player SELECT id, $$2 FROM c`.
2. **Let a constraint refuse duplicates** (`UNIQUE`, `EXCLUDE`), never a read followed by a write. `plain_failure` turns it into
   409, and an impossible value or a missing reference into 400.
3. **Compare and write in one statement** when a decision depends on a row:
   `UPDATE account SET cents = cents - $$2 WHERE id = $$1 AND cents >= $$2`, then look at `rows.changed(0)`.
4. **Moving between two rows** is one `ask` with two questions: first `SELECT ... WHERE ... ORDER BY id FOR UPDATE` on both
   rows, so that two moves in opposite directions cannot block each other, then `WITH t AS (UPDATE ... AND qty >= $$3
   RETURNING ...) UPDATE ...`. It worked if `rows.changed(1) == 1`.
5. `Lost` and `TimedOut` mean a write **may** have happened. Do not repeat it blindly.
6. An index out of bounds or an overflow in a handler ends the whole process. Use `get_cloned`, `??` and `parse_*`, and run it
   under something that restarts it.

## Check your work

Start it, then try with `curl`: a good request, a malformed one, a missing row, and the same write many times at once.
