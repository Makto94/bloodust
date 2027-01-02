[BlooDust](../README.md)

# Upgrading

## From 0.2.6 to 0.2.7

Change the tag in `package.blood` to `v0.2.7`, then `BLOOD_TOOLCHAIN=local blood pkg update`, `blood check && blood test`. The database stays as it is, and so does the way back.

- **New, and off until you ask for it**: with `quick_ms: 250` in `bloodust.Options` a few slow pages no longer stop the quick ones. Twelve reads of 3 seconds used to give 504 to
  forty short pages out of forty; now all of them answer. Forms, payments, `c.hold()` and jobs are as before. Read [what it costs and when not to](production.md#slow-pages-beside-the-quick-ones)
  first: it opens two more connections for each process.
- **The log is shorter when PostgreSQL is away or the line is full**: one line a second for each page and reason, with how many requests had it, instead of one for each request. If
  something of yours counts those lines, count the number in them.

## From 0.2.5 to 0.2.6

Change the tag in `package.blood` to `v0.2.6`, then `BLOOD_TOOLCHAIN=local blood pkg update`, `blood check && blood test`. The database stays as it is, and so does the way back. What
you may notice:

- **A form that is not UTF-8 gets 400 before its handler.** Before, one byte such as a raw `é` of Latin-1 emptied all its fields, and `%F2` was saved as it is written. A page or a
  script in Latin-1 that sends forms here must send UTF-8 (`accept-charset="utf-8"` on its `<form>`).
  The same holds for a handler that reads the body by itself: a notice from another service in Latin-1, sent as a form, gets 400 too.
- **A word after the command is refused**: `your-program migrate --dry-run` ends with 1 and touches nothing. Before, it ran the steps. Look at how your units and scripts start it.
- **`dust.Trial` does what the server does.** It stops with 500 after 100 trips, 99 for a job, and after `.refused("40001")` or `.refused("40P01")` it begins the transaction again
  instead of ending with 503: a trial of that gives the answers again after the refusal, and one that wants the 503 refuses 41 times.
- While a table is locked, a new connection waits for it up to `timeout_ms` more, instead of being left behind for another: the program stays near the number of connections that
  [production](production.md) promises, where it had gone to twice as many and more. A start during the lock waits too, instead of ending after 2 seconds. The other side of it: when the
  network dies just as a connection prepares its statements, the program answers again after about 6 seconds, where it took 1.
- The example limits who enters in all, not only by address and by name. If you copied it, copy that line too.

Worth a look in [production](production.md), where the advice was not enough: the lines for systemd, the permissions of the user that serves, the port in `Host` for a site on a port of its own, and how large a request may be.

## From 0.2.4 to 0.2.5

Change the tag in `package.blood` to `v0.2.5`, then `BLOOD_TOOLCHAIN=local blood pkg update`, `blood check && blood test`. Nothing else, and nothing to undo if
you go back. While PostgreSQL restarts, who comes now waits up to 3 seconds instead of getting 503: see
[what happens when something breaks](engine.md#what-happens-when-something-breaks).

## From 0.2.3 to 0.2.4

0.2.4 is for Blood 0.0.30, which by itself refuses a project pinned to an older version.

1. Install [Blood 0.0.30](https://github.com/anomalyco/blood/releases/tag/v0.0.30).
2. In `package.blood`, change the tag of `dust` to `v0.2.4`, and give `crypto.awslc` its new permission:
   `Dep { name: "crypto.awslc", source: .Blood, allow_ffi: true, caps: [.Random] }`.
3. If you have `toolchain:` in a manifest, write `"0.0.30"` there.
4. `BLOOD_TOOLCHAIN=local blood pkg update`, then `blood check && blood test`.

Sessions, saved passwords, tables and jobs stay as they are, and so does the way back to 0.2.3.

## From 0.2.2 to 0.2.3

Add the two dependencies and change `provide` as in [your own project](your-project.md), or nothing changes for TLS and passwords. Saved passwords stay
valid. Sessions are signed in a new way; those of 0.2.2 still hold, until you set `old_sessions: false`. Do that once `session_days`
have passed. 0.2.2 does not read the new ones: if you go back, or run both at once, people may have to sign in again.
