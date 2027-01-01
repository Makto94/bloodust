# Two loops, the same answers

BlooDust can run on two HTTP loops: the one of Blood's `pkg/http`, and its own lighter one (`front: .Lean`). These programs
check that a client cannot tell which one it met.

`main.blood` is a server with every kind of route. Prepare a PostgreSQL with `twins.sql`, start the server with `LEAN=0` or
`LEAN=1`, and run, on the same machine:

- `python3 twins.py record A.json` with one loop, then `B.json` with the other, then `python3 twins.py compare A.json B.json`.
  It sends good, strange and broken requests, whole and in pieces, and 300 damaged at random. Only the date, and the order
  of the headers, may differ.
- `python3 storm.py 30 "psql -qtAX <database> -c" "<command that stops the server>"`. Clients pipeline, vanish, read slowly;
  a table changes type and PostgreSQL drops its connections. Then the server is stopped at full load. Every answer must
  belong to its request and every confirmed write must be in the table.
- `fds.py PROGRAM`, with `TWINS_URL`: thousands of clients come, break off half way or are refused, and no socket may be left open.
- `away.py PROGRAM "psql command" "restart command"`: PostgreSQL restarts under numbered writes. Only who was already on the way may hear 503.
- `hold.py`, `crew.py PROGRAM ...`, `stale.py PROGRAM ...`, `tail.py`, `drain.py`, `stop.sh` and `tls.sh PROGRAM`: transactions held open while
  connections die, workers that fall, connections that died at rest, a slow query in front of quick ones, stopping under load, and TLS with
  real certificates. The first lines of each say what it wants.

[`../dust`](../dust) does the same to the framework: `break.py` moves money between accounts, kills connections, and counts; `stop.py` stops it
at work; `rest.py` puts a firewall in the way that forgets.
