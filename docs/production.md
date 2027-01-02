[BlooDust](../README.md)

# In production

- Build with `blood build --release -o out/notes`, then `out/notes migrate` and `out/notes`. `blood run` is for trying: it is much slower.
- Put a proxy with HTTPS in front, and let it pass the `Host` header, against which forms are checked, and add the address of the visitor. In nginx:
  `proxy_set_header Host $host; proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`. `$host` leaves the port out: a site on a port of its own
  writes `$host:$server_port`, or its own forms may get 403. Not `$http_host`, which is empty in HTTP/3. Whoever reaches the program without the proxy can write any address, and pass the limits that count by address.
- A request may have 8 KiB of head, cookies included, in 32 lines at most (431, or 414 for a long address), and 1 MiB of body (413). Cookies of an old site on the same
  name, and the lines that a CDN adds, can go past that. Raise it in `main`, with the `Dep` of [`bloodust`](your-project.md):
  `dust.Settings { engine: bloodust.Options { http: http.Config { max_head: 32_768, max_headers: 100, max_body: 5_242_880 } } }`. nginx has limits of its own:
  `large_client_header_buffers 4 32k;` for a line over 8 KiB, which it refuses with 400, and `client_max_body_size 5m;`. **The program's log does not show these refusals**: Blood's HTTP loop gives
  them by itself. Look for 413, 414 and 431 in the log of the proxy. Only with `front: .Lean` the log counts them, in a line a minute at most for each reactor.
- Set `WORKERS=2` or more. In Blood a bug such as an index out of bounds ends its process: the others then go on while a new one
  starts. The requests it was serving are cut. Keep a supervisor too: when PostgreSQL is away at the start, the program ends. In systemd `Restart=always`
  alone is not enough: it gives up after 5 tries, here within a second, and the site stays down when PostgreSQL is back. Write

  ```ini
  [Unit]
  StartLimitIntervalSec=0

  [Service]
  Restart=always
  RestartSec=2
  ```
- Leave room in `max_connections`: it keeps `workers × (reactors × (links + slow_links + held_links) + 1)` connections, with `workers` at
  least 1. By default that is 7, and 14 with `WORKERS=2`; with `quick_ms`, 9 and 18. Keep a few more free: while a table stays locked for longer than twice `timeout_ms`, the program closes the
  connections that stand still and opens others, and PostgreSQL takes up to `timeout_ms` to let the old ones go. We saw 9 and 18.
- On `front: .Lean` a process takes 60,000 clients at most, all reactors together, even if `max_conns` says more. For more, add workers.
- A process holds 4 transactions at once (`held_links`); the others wait, also those that touch other rows, and get 503 when it takes too long.
  Raise it if yours wait for each other often.
- The user of PostgreSQL that serves need not own the tables. Let the owner run `your-program migrate`, and then, once, as the same owner and with the names of your
  user and tables in place of `web` and `note`:

  ```sql
  GRANT SELECT ON dust_step TO web;
  GRANT SELECT, INSERT, UPDATE, DELETE ON dust_hit, dust_job, note TO web;
  GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO web;
  ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO web;
  ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE ON SEQUENCES TO web;
  ```

  A `serial` column needs the sequences. The last two lines are for the tables that this owner will make in later migrations: without them those work for the owner, and
  for the site they are a 500. Neither the start nor `/up` notices a missing permission: PostgreSQL looks at it when the statement runs, and then the log names it.
- Connect directly: PgBouncer in its usual configuration refuses it.
- A release: `your-program migrate`, then stop the old one and start the new one. With `share_port` in `bloodust.Options` the new one may start
  first: about one request in a thousand was cut in our trial, those that reached the old one as it closed. A stop answers whoever is waiting, for up to 16 seconds (`drain_ms`), and the log says what it had to cut. Docker kills after 10 seconds: give it `--stop-timeout 20`. A stop begins no other job and lets
  the one at hand end. With workers it is cut 19 seconds after the stop, and done again later; without them the stop waits for it, however long.
- The version before can be started again after a migration, as long as its statements still work.
- While one program is at the steps of the database, the others that start wait for it, and do not serve yet: after 3 seconds their log says so. Do not restart the site during a long
  migration. One that starts while a table is locked waits up to `timeout_ms` for it, then ends and says which statement waited;
  with `WORKERS=2` or more its processes start again until the table is free.
- A password costs about 50 ms of a processor. One thread checks them, about 20 a second (`sum_hands`): more are 504, for everybody. Limit who enters **and** who joins, by
  address and in all, as the example does. The limit in all is a trade: whoever has the addresses to reach it keeps everybody else out, so it must be more than one address
  may use, and for entering it lasts 10 seconds and not a minute.
- `c.work` has one thread too (`hands`): calls of 3 seconds pass one at a time. Work that has begun is finished also when its visitor has had a 504,
  so let the other service refuse the same payment twice.
- A job with a bug ends its process at each try, and the log says its number: `DELETE FROM dust_job WHERE id = ...`.
- For a database on another machine use `sslmode=verify-full`. `prefer`, the default, accepts one without TLS; on this machine it does without.
  Whenever there is TLS the certificate is checked, also with `require`: it must be known to the system or be in `roots_pem` of
  `bloodust.Options`, and the address must hold the name written in it.

## Slow pages beside the quick ones

With the settings of the start twelve pages that read for 3 seconds are enough to give 504 to forty quick ones that come with them. One number prevents it:
`dust.Settings { engine: bloodust.Options { quick_ms: 250 } }`. PostgreSQL then stops a statement of a GET that takes longer than 250 ms, and `dust` asks it again on the
slow connections, where it has 30 seconds (`slow_timeout_ms`). All fifty-two pages arrive. The handler does not notice.

- **Only what can be asked again is stopped**: a GET, before `c.hold` and before `c.work`. Forms, payments, transactions and jobs keep `timeout_ms`, and so does the time in
  line. Do not lower `timeout_ms` instead: it stops the writes too, and a payment that waits a second for a locked table is lost.
- **Nothing is done twice.** Only the questions that PostgreSQL says it has stopped are asked again, and they were undone together; the answers of the earlier trips stay, so `c.limit`
  counts once. When the connection ends, or the answer does not come, nothing is asked again: 503 or 504, as without it.
- It opens two more connections for each reactor (`slow_links`, when you left it at 0): 9 by default, not 7. Without room for them in `max_connections` the pages that
  take longer than `quick_ms` are a 503.
- Two things want `c.take_your_time()` in a GET, or the page is wrong with `quick_ms`: a function that catches the stop by itself (`EXCEPTION WHEN query_canceled`) and answers
  something else, and `SET TRANSACTION` as the first question, which PostgreSQL then refuses.
- A slow page takes `quick_ms` more than before. One that you know is slow says so with `c.take_your_time()`, and loses nothing.
- Each trip of a GET costs PostgreSQL some 9 microseconds more of a processor, where the shortest read takes 33. With `quick_ms` at 0 nothing more is sent.
- When PostgreSQL stops 18 of the last 20 there is hardly a quick page to protect, as when the whole database is slow: for ten seconds nothing is stopped, and the log says so.
- PostgreSQL's own log has a line for each statement it stops. A GET that calls a procedure with a `COMMIT` inside gets a 500 (`2D000`): it needs `c.take_your_time()`.

## What to know before you choose it

- **A handler starts again for every trip**, so one that asks in a loop does the work of the earlier rounds again. Ask together
  what can go together. After 100 trips it is stopped.
- **A session cannot be taken back** before it expires, `session_days` after the last `c.remember`: the cookie holds it. Whoever needs to sign people out keeps a number in the
  table and compares it. The visitor can read what is inside.
- **A job may be done twice** if the server, or its connection to PostgreSQL, ends in the middle; what it writes in PostgreSQL after `c.hold()?` is not. Each process does one at a time.
- Files under `/static/` are at most 2 MiB each: they are kept in memory. Let the proxy serve larger ones.
- A slow query holds back the ones behind it on the same connection: set `slow_links` and call
  `c.take_your_time()` first, or have it done [by itself](#slow-pages-beside-the-quick-ones).
- After changing the type of a column that you compare or write, restart the application.
- `md5` passwords are refused, and so is a password in clear.
- [What happens when something breaks](engine.md#what-happens-when-something-breaks), tried with real faults.
