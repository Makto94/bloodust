[BlooDust](../README.md)

# Upgrading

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
