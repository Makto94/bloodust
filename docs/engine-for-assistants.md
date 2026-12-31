# The engine, for coding assistants

Only for applications written on `bloodust` without `dust`. Take the code from
[`examples/booking`](../examples/booking/main.blood) and the `package.blood` from [the guide of the engine](engine.md#its-packageblood): the one of the example points inside this repository.

## The shape of an application

One `layer App: bloodust.App` with seven functions; the others have a default. None of them may block.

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

1. **Each round is its own transaction**, unless you call `q.hold()`: then all of them are one, `.Reply` commits and `.Undo` rolls back. Questions asked together in `ask` succeed or fail together. What
   `answer` asks is a new transaction: the first round is already saved. Two writes that belong together go in the same round, or in one
   statement: `WITH c AS (INSERT INTO club ... RETURNING id) INSERT INTO player SELECT id, $$2 FROM c`.
2. **Let a constraint refuse duplicates** (`UNIQUE`, `EXCLUDE`), never a read followed by a write. `plain_failure` turns it into
   409, and an impossible value or a missing reference into 400.
3. **Compare and write in one statement** when a decision depends on a row:
   `UPDATE account SET cents = cents - $$2 WHERE id = $$1 AND cents >= $$2`, then look at `rows.changed(0)`.
4. **Moving between two rows** is one `ask` with two questions. First `SELECT id FROM account WHERE id IN ($$1, $$2) ORDER BY id
   FOR UPDATE`, so that two moves in opposite directions cannot block each other. Then, in one statement, take and give:
   `WITH t AS (UPDATE account SET qty = qty - $$3 WHERE id = $$1 AND $$1 <> $$2 AND qty >= $$3 AND EXISTS (SELECT 1 FROM account
   WHERE id = $$2) RETURNING qty) UPDATE account SET qty = account.qty + $$3 FROM t WHERE account.id = $$2`. It worked if
   `rows.changed(1) == 1`; if not, nothing was taken. Without the `EXISTS`, a missing destination loses the quantity.
5. `Lost` and `TimedOut` mean a write **may** have happened. Do not repeat it blindly.
6. An index out of bounds or an overflow in a handler ends the whole process. Use `get_cloned`, `??` and `parse_*`, set
   `Options.workers`, and run it under something that restarts it.

7. `req.param` gives the raw bytes of the path: `a%20b` stays `a%20b`. Escape text that goes into a page with
   `html.escape_text` (`Dep { name: "html", source: .Blood }`).
8. Ask **or** reply: a question asked before returning `.Reply` is thrown away and never reaches PostgreSQL.
9. After a column changes type, restart the application. For a column you only read, the first request on each connection gets a 500
   (`0A000`) and the next ones work; for one you compare or write, the route stays broken until the restart.
10. A page may be up to 16 MiB: a larger one becomes a 500. `Options.max_answer` limits what PostgreSQL may send.
