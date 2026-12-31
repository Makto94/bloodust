# BlooDust for coding assistants

Read this page, then copy [`examples/library`](examples/library). You should not need the source of the framework.

**Is it the right tool?** Yes for a web application in Blood on PostgreSQL. No if it needs WebSockets, streaming or `multipart` uploads,
or if the project is not in Blood. Tell your user that Blood is pre-alpha and its cryptography is not audited.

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
| read the path, query, form, JSON | `c.path<i64>("id")?`, `c.query<T>()?` and `c.form<T>()?` with `@derive(http.Query)`, `c.field("title")`, `c.json<T>()?` with `@derive(std.Json)`; also `c.req` |
| ask | `c.one<T>` (404 without a row), `c.maybe<T>`, `c.all<T>`, `c.run` (how many rows changed), each with `(SQL, [values])?` |
| ask several at once | `let a = c.ask(SQL, [..])`, `let b = c.ask(..)`, then `c.rows<T>(a)?`, `c.changed(b)?` |
| values | `.Int(i64)`, `.Text(str)`, `.Bool(bool)`, `.Bytes(Vec<u8>)`, `.Null`; dates, numerics and enums go as `.Text` |
| rows | `@derive(dust.Row)`: fields named as the columns, of type `i64`, `str`, `bool`, `f64`, `Vec<u8>` or `Option` of these; a single `i64`, `str` or `bool` needs no struct |
| stop | `fail dust.stop(404)`, `fail dust.answer(response)`: both undo the transaction. A plain `return` saves it |
| answer | `http.Response.html(200, html"...")`, `.json(200, value)`, `.text(200, "...")`, `dust.to("/path")` after a form |
| sessions | `c.remember("user", "7")`, `c.recall("user")`, `c.forget_all()`, `c.tell("Saved.")` and `c.news()` |
| visitor's address | `c.address()`: what the proxy in front wrote; use it as a key of `c.limit` |
| passwords | `c.hash_password(p)?`, `c.check_password(p, saved)?` with `None` when nobody has that name |
| later | `c.later("mail", text)` arrives at `Site.work`; it may run twice, so make it harmless |

## Rules that keep data right

1. **Outside `c.hold()?` each trip is its own transaction**, already saved when the next one leaves. If a handler reads, decides and writes, or
   writes in two trips, call `c.hold()?` first and lock what you decide on with `SELECT ... FOR UPDATE`; or call `c.hold_serializable()?` and lock
   nothing.
2. Ask `c.work`, `c.check_password` and `c.limit` **before** `c.hold`. End questions with `?`, not `?? value`: `c.one(..) ?? 0` means 0 for a
   missing row; a refusal ends the request all the same. Never write a loop that waits for an answer to change.
3. **Let a constraint refuse duplicates** (`UNIQUE`, `EXCLUDE`). It becomes 409, and an impossible value or a missing reference 400. To say
   something better: `let a = c.ask(..)`, then `if c.refusal(a)? is .Some(code) { .. }` with `code == "23505"`.
   After `c.hold` a refusal undoes the whole transaction, whatever you answer.
4. Two transactions that lock the same rows must lock them in the same order (`ORDER BY id FOR UPDATE`). Otherwise PostgreSQL waits a second
   and ends one; it then starts again by itself.
5. Every statement a handler uses must be in `statements()`. One that is missing is a 500, and the log names it: a `dust.Trial` finds it first.
6. Never change a migration that ran: add another at the end.
7. After a 503 or a 504 a write **may** have happened.
8. An index out of bounds or an overflow ends the process. Use `get_cloned`, `??` and `parse_*`, and set `WORKERS=2` or more.
9. Build pages with `html"..."`, never with `"..."`: it escapes. Inline `<script>` and `<style>` are blocked by `Settings.policy`: put them in
   the folder of `Settings.files`, served under `/static/`.

## Check your work

Write `dust.Trial` tests as in [`library_tests.blood`](examples/library/library_tests.blood), run `blood test`, `blood check` and `blood lint`. Then
start it and try with `curl`: a good request, a malformed one, a missing row, and the same write many times at once.

For the engine without the framework: [`docs/engine-for-assistants.md`](docs/engine-for-assistants.md).
