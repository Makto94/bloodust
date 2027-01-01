[BlooDust](../README.md)

# Cryptography

Your `main` chooses it. The examples and the template take [AWS-LC](https://github.com/aws/aws-lc), a maintained C library, and the
reference Argon2, through Blood's `crypto.awslc` and `tls.awslc`. They do the passwords, the signature of the sessions, the sign-in to
PostgreSQL and TLS to it.

- **The libraries are maintained, the way to them is not proven.** Blood's authors call their bindings early and unaudited.
- **It is C inside your process**, and Blood does not contain it. That is what `allow_ffi: true` says in `package.blood`.
- **The first build downloads the library**, checked by its SHA-256. `blood pkg fetch` does it beforehand. There is none for Alpine (musl),
  Windows on ARM or WebAssembly: use an image with glibc, such as Debian.
- **TLS to PostgreSQL is 1.3 only.** HTTPS for your visitors is the work of the proxy in front.
- **The keys of a TLS connection are not renewed** while it lives. Blood's own TLS does that every 8 million records, `tls.awslc` leaves it to
  the caller, and `tls.io` gives no way to ask for it.
- **Still Blood's own code:** random names and tags of files (BLAKE3), one SHA-256 inside the sign-in to PostgreSQL, the comparison of two signatures, and reading sessions from before 0.2.3.

`provide { crypto.Unaudited, tls.Unaudited, .. }` takes Blood's own cryptography instead, without C. Use it to try things, not for people's data.
