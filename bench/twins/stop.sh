#!/usr/bin/env bash
# Starts and stops a build of twins.main many times under load: every stop must be clean.
# Usage: DATABASE_URL=... stop.sh PROGRAM TIMES
P=$(realpath "$1"); H=$(cd "$(dirname "$0")" && pwd); bad=0; O=$(mktemp)
for i in $(seq "$2"); do
  psql -q "$DATABASE_URL" < "$H/twins.sql" 2>/dev/null
  TWINS_URL=${TWINS_URL:-$DATABASE_URL} LEAN=${LEAN:-1} REACTORS=${R:-2} "$P" > "$O" 2>&1 & S=$!
  for _ in $(seq 40); do curl -fsS -o /dev/null localhost:8080/hello/a 2>/dev/null && break; sleep .05; done
  python3 "$H/storm.py" "${SECS:-4}" "psql -qtAX $DATABASE_URL -c" "kill -TERM $S" > "$O.s" 2>&1 || { bad=1; tail -3 "$O.s"; }
  wait $S; r=$?; [ $r = 0 ] || { echo "stop $i: exit $r"; bad=1; head -${TRACE:-6} "$O"; }
done
rm -f "$O" "$O.s"; exit $bad
