#!/usr/bin/env bash
# Changes a COPY of BlooDust so that every query has a Sync of its own, as TechEmpower asks and as axum + tokio-postgres
# do. BlooDust itself sends one Sync per request. Run it in a throwaway clone, then OUT=dust-strict ./compare.sh build
# and BIN=dust-strict ./compare.sh round ... In bench/results we added the word "strict" to its lines. It is for measuring
# only: after a refused query it would mix up the replies, so its rounds count only with errors=0.
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -I - <<'P'
def swap(path, old, new):
    text = open(path, encoding="utf8").read()
    assert text.count(old) == 1, (path, old)
    open(path, "w", encoding="utf8", newline="\n").write(text.replace(old, new))
swap("bloodust/question.blood", r'q.bytes.push_str("E\0\0\0\t\0\0\0\0\0")', r'q.bytes.push_str("E\0\0\0\t\0\0\0\0\0S\0\0\0\x04")')
swap("bloodust/link.blood", '        l.ask.push_str("S\\0\\0\\0\\x04")\n', "")
swap("bloodust/link.blood", '        l.later.push_str("S\\0\\0\\0\\x04")\n', "")
swap("bloodust/answer.blood", "if a.refused is .None && a.parts.len() != asked.len() { return .Broken }",
     "if a.refused is .None && a.parts.len() < asked.len() { continue }")
P
