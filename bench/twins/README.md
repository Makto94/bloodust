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
