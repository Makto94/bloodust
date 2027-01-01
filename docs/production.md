[BlooDust](../README.md)

# In production

- Build with `blood build --release -o out/notes`, then `out/notes migrate` and `out/notes`. `blood run` is for trying: it is much slower.
- Put a proxy with HTTPS in front, and let it pass the `Host` header, against which forms are checked, and add the address of the visitor. In nginx:
  `proxy_set_header Host $host; proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`. Whoever reaches the program without the proxy
  can write any address, and pass the limits that count by address.
- Set `WORKERS=2` or more. In Blood a bug such as an index out of bounds ends its process: the others then go on while a new one
  starts. The requests it was serving are cut. Keep a supervisor too, such as systemd with `Restart=always`: when PostgreSQL is away at
  the start, the program ends.
- Leave room in `max_connections`: it keeps `workers × (reactors × (links + slow_links + held_links) + 1)` connections, with `workers` at
  least 1. By default that is 7, and 14 with `WORKERS=2`.
- On `front: .Lean` a process takes 60,000 clients at most, all reactors together, even if `max_conns` says more. For more, add workers.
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
- [What happens when something breaks](engine.md#what-happens-when-something-breaks), tried with real faults.
