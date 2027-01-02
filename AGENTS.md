# BlooDust for coding assistants

Read this page. To start, copy the folder [`template`](template), run `blood pkg lock` and `blood test`, and take the code you need from
[`examples/library`](examples/library). Do not copy the folder of the example: its `package.blood` points inside this repository. To name
something of the engine, such as `bloodust.Options` or `bloodust.on_one_line`, add its `Dep` as [Your own project](docs/your-project.md) shows.
You should not need the source of the framework.

**Is it the right tool?** Yes for a web application in Blood on PostgreSQL. No if it needs WebSockets, streaming or `multipart` uploads,
or if the project is not in Blood. Tell your user that Blood is pre-alpha and its bindings to AWS-LC are not audited. Provide `crypto.awslc` and `tls.awslc`, as the template does, never `Unaudited` for real people; they need glibc, not Alpine.

## Before you write

- Blood changes often and is not in your training data. Its own guide ships with the compiler: `share/blood/skill/SKILL.md` in the
  toolchain folder, or `blood guide`. Read it first.
- Run `blood check` after every edit: it takes seconds and its errors say what to write instead.
- Common slips: no `let mut` (write `let x = 0`, then `x += 1`); in SQL inside a Blood string write `$$1`, not `$1`; text is built with
  `"${x}"`; a `const` text that goes into a `Vec<str>` needs `.clone()`.

## The shape of an application

```blood
layer Notes: dust.Site {
    fn routes(mut r: dust.Routes) {
        r.get("/notes/{id}") { c => try note(mut c) }
        r.post("/notes") { c => try add(mut c) }
    }
    fn statements() -> Vec<str> { [NOTE.clone(), ADD.clone()] }
    fn migrations() -> Vec<str> { ["CREATE TABLE note (id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, title text NOT NULL)"] }
}

fn note(mut c: dust.Ctx) -> http.Response fails { dust.Stop } {
    let n = c.one<Note>(NOTE, [.Int(c.path<i64>("id")?)])?
    http.Response.html(200, html"<h1>${n.title}</h1>")
}
```

Optional: `work(name, input) -> Option<str>` for jobs and slow work, `oops(status) -> http.Response` for the error page. `main` is one line:
see the example.

**A handler runs again from its first line each time an answer arrives.** So it may only use its `Ctx`: `c.now` for the time, `c.token()` for
something random. The compiler refuses a clock, a file, a socket or a print in it. Put those in `work`.

| To | Write |
|---|---|
| read the path, query, form, JSON | `c.path<i64>("id")?`, `c.query<T>()?` and `c.form<T>()?` with `@derive(http.Query)`, `c.field("title")`, `c.json<T>()?` with `@derive(std.Json)`; also `c.req`. A checkbox for a `bool` needs `value="true"`, and a field of type `Option<bool>`: a browser sends nothing when it is not checked. A form with more than 1000 fields gets 413, one that is not UTF-8 400 |
| ask | `c.one<T>` (404 without a row), `c.maybe<T>`, `c.all<T>`, `c.run` (how many rows changed), each with `(SQL, [values])?` |
| a slow page | `c.take_your_time()` before the first question, with `slow_links` in `bloodust.Options`; or `quick_ms: 250` there, and every GET that turns out slow [moves by itself](docs/production.md#slow-pages-beside-the-quick-ones). `Trial.quick()` tries a page with it |
| ask several at once | `let a = c.ask(SQL, [..])`, `let b = c.ask(..)`, then `c.rows<T>(a)?`, `c.changed(b)?` |
| values | `.Int(i64)`, `.Text(str)`, `.Bool(bool)`, `.Bytes(Vec<u8>)`, `.Null`; dates, numerics and enums go as `.Text` |
| rows | `@derive(dust.Row)`: fields named as the columns, of type `i64`, `str`, `bool`, `f64`, `Vec<u8>` or `Option` of these; a single `i64`, `str` or `bool` needs no struct. `sum` and `avg` are numerics: write `sum(cents)::bigint` |
| stop | `fail dust.stop(404)`, `fail dust.answer(response)`: both undo the transaction. A plain `return` saves it |
| answer | `http.Response.html(200, html"...")`, `.json(200, value)`, `.text(200, "...")`, `dust.to("/path")` after a form |
| sessions | `c.remember("user", "7")`, `c.recall("user")`, `c.forget_all()`, `c.tell("Saved.")` and `c.news()` |
| visitor's address | `c.address()`: what the proxy in front wrote; use it in the key of `c.limit`, with the name: a limit by name alone lets a stranger keep its owner out. Begin the key of each limit with a word of its own |
| passwords | `c.hash_password(p)?`, `c.check_password(p, saved)?` with `None` when nobody has that name |
| later | `c.later("remind", "7")` or `c.later_in(3600, "remind", "7")`, and in `routes` `r.job("remind") { c => try remind(mut c) }`: a handler like the others, where `c.input` is `"7"` and the end is `dust.done()`. `fail` has it tried again. Each statement has 25 seconds: split long chores. Without a handler it goes to `Site.work`, which must return `None` for names it does not know |
| a job that repeats | the last thing the handler asks is `c.later_in(86400, "sweep", "")`, or it begins with `c.hold()?`: then it never becomes two; a migration step leaves the first: `INSERT INTO dust_job (name, input) VALUES ('sweep', '')` |
| call another service | `c.work("pay", text)?`, done by `Site.work` away from the page: `None` when it gave up |

## Rules that keep data right

1. **Outside `c.hold()?` each trip is its own transaction**, already saved when the next one leaves. If a handler reads, decides and writes, or
   writes in two trips, call `c.hold()?` first and lock what you decide on with `SELECT ... FOR UPDATE`; or call `c.hold_serializable()?` and lock
   nothing. Write the rows in the same order everywhere, such as by id: an `UPDATE` locks them too.
2. Ask `c.work`, `c.check_password` and `c.limit` **before** `c.hold`. `c.later` comes **after** `c.hold`, or it is saved even if the
   transaction is undone. End questions with `?`, not `?? value`: `c.one(..) ?? 0` means 0 for a
   missing row; a refusal ends the request all the same. Never write a loop that waits for an answer to change.
   A job may run twice, as when the machine goes down half way, so make it harmless: call `c.hold()?` first and what it writes counts once. `c.work` comes before `c.hold` there too.
3. **Let a constraint refuse duplicates** (`UNIQUE`, `EXCLUDE`). It becomes 409, and an impossible value or a missing reference 400. To say
   something better: `let a = c.ask(..)`, then `if c.refusal(a)? is .Some(code) { .. }` with `code == "23505"`.
   After `c.hold` a refusal undoes the whole transaction, whatever you answer.
4. Two transactions that lock the same rows must lock them in the same order (`ORDER BY id FOR UPDATE`). Otherwise PostgreSQL waits a second
   and ends one; it then starts again by itself.
5. Every statement a handler uses must be in `statements()`. One that is missing is a 500, and the log names it: a `dust.Trial` finds it first.
6. Never change a migration that ran: add another at the end. On a large table: `"-- alone\nCREATE INDEX CONCURRENTLY IF NOT EXISTS ..."`, alone in its step.
   A step that waits for a lock stops every page that uses the table, and after `timeout_ms` the others too: begin it with `SET LOCAL lock_timeout = '3s';`.
7. After a 503 or a 504 a write **may** have happened.
8. `SET` in a statement changes the connection for everybody: only `SET LOCAL`, after `c.hold`. `ROLLBACK TO SAVEPOINT` is not supported: it ends the transaction.
9. An index out of bounds or an overflow ends the process. Use `get_cloned`, `??` and `parse_*`, and set `WORKERS=2` or more.
10. Build pages with `html"..."`, never with `"..."`: it escapes. Inline `<script>` and `<style>` are blocked by `Settings.policy`: put them in
   the folder of `Settings.files`, served under `/static/`.

## Check your work

A `Trial` with status 0 has no answer for a question: `end.why` says which. `Trial.job("remind", "7")` tries a job. After `.refused("40001")` the transaction begins again, as on
the server: give the answers again.

Write `dust.Trial` tests as in [`library_tests.blood`](examples/library/library_tests.blood), run `blood test`, `blood check` and `blood lint`. Then
start it and try with `curl`: a good request, a malformed one, a missing row, and the same write many times at once.

For the engine without the framework: [`docs/engine-for-assistants.md`](docs/engine-for-assistants.md).
