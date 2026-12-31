#!/usr/bin/env bash
# TLS to PostgreSQL, tried for real: who is trusted, who is refused, and what happens under load.
# Usage: tls.sh PROGRAM (a build of twins.main). Needs root, openssl, a PostgreSQL 18 it may start and python3.
set -u
P=$(realpath "$1"); D=$(mktemp -d); H=$(cd "$(dirname "$0")" && pwd); B=${PGBIN:-/usr/lib/postgresql/18/bin}; PORT=5499; bad=0
grep -q db.test /etc/hosts || echo "127.0.0.1 db.test other.test" >> /etc/hosts
cd "$D" || exit 1
S=; clean() { kill -9 $S 2>/dev/null; su postgres -c "$B/pg_ctl -D $D/pg -m immediate stop" >/dev/null 2>&1; cd /; rm -rf "$D"; }
trap clean EXIT; trap "exit 1" INT TERM
ca() { openssl ecparam -name prime256v1 -genkey -noout -out "$1.key"; openssl req -x509 -new -key "$1.key" -days 30 -subj "/CN=$1" -out "$1.pem" 2>/dev/null; }
ca good; ca stranger
openssl ecparam -name prime256v1 -genkey -noout -out server.key; openssl req -new -key server.key -subj "/CN=db.test" -out server.csr 2>/dev/null
printf 'subjectAltName=DNS:db.test\nbasicConstraints=CA:FALSE\n' > ext
openssl x509 -req -in server.csr -CA good.pem -CAkey good.key -CAcreateserial -days 30 -extfile ext -out server.pem 2>/dev/null
chmod 755 "$D"; mkdir pg; cp server.key pgkey; chown postgres pg pgkey; chmod 600 pgkey
su postgres -c "$B/initdb -D $D/pg -A scram-sha-256 --pwfile=<(echo prova) >/dev/null"
printf 'hostssl all all 127.0.0.1/32 scram-sha-256\nhostnossl all all 127.0.0.1/32 reject\nlocal all all trust\n' > pg/pg_hba.conf
pg() { su postgres -c "$B/pg_ctl -D $D/pg -l $D/pg/log -w -t 20 -o '-p $PORT -k $D/pg -c ssl=$1 -c ssl_cert_file=$D/server.pem -c ssl_key_file=$D/pgkey -c fsync=off -c max_connections=200' $2" >/dev/null; }
pg on start || { echo "PostgreSQL does not start on port $PORT"; exit 1; }; Q="psql -qtAX -h $D/pg -p $PORT -U postgres postgres"; $Q < "$H/twins.sql" 2>/dev/null
serve() { env TWINS_URL="postgres://postgres:${W:-prova}@$1:$PORT/postgres?sslmode=$2" ROOTS_PEM="$3" LEAN=${LEAN:-0} REACTORS=${R:-1} "$P" > out 2>&1 & S=$!; for _ in $(seq 40); do curl -fsS -o /dev/null localhost:8080/hello/a 2>/dev/null && return 0; kill -0 $S 2>/dev/null || return 1; sleep .1; done; return 1; }
stop() { kill $S 2>/dev/null; wait $S 2>/dev/null; }
must() { if [ "$2" = "$3" ]; then echo "ok    $1"; else echo "WRONG $1: wanted $2, got $3 ($(tail -1 out | cut -c1-200))"; bad=1; fi; }
# ONLY_STORM=1 goes straight to the load.
try() { [ -n "${ONLY_STORM:-}" ] && return; serve "$2" "$3" "$4" && r=up || r=refused; [ $r = up ] && r=$(curl -s localhost:8080/ask/hi | cut -c1-2); stop
  # A refusal must have the right reason, or a server that is not there would pass for one.
  if [ "$r" = refused ] && grep -qiE "$5" out; then r=$5; fi; must "$1 [$(tail -1 out | cut -c1-130)]" "$5" "$r"; }
GOOD=$(cat good.pem); BAD=$(cat stranger.pem)
try "verify-full, the right authority" db.test verify-full "$GOOD" hi
try "require also checks the certificate" db.test require "$BAD" "certificate|trust|unknown"
try "a certificate for another name" other.test require "$GOOD" "name|certificate"
try "the system's authorities do not know ours" db.test require "" "certificate|trust|unknown"
try "prefer uses TLS with another machine" db.test prefer "$GOOD" hi
python3 -c "
import socket, time
l = socket.create_server(('127.0.0.1', 5498)); held = []
while True: held.append(l.accept()[0])" & MUTE=$!; sleep .5
OLD=$PORT; PORT=5498; began=$(date +%s%3N); try "a server that accepts and never speaks" db.test require "$GOOD" "in time|timed out|not ready|within"; PORT=$OLD; kill $MUTE
[ $(($(date +%s%3N) - began)) -lt 4500 ] || { echo "WRONG it waited $(($(date +%s%3N) - began)) ms for a mute server"; bad=1; }
W=wrong try "a wrong password" db.test require "$GOOD" "password"
try "no TLS asked, and the server insists" db.test disable "" "pg_hba|rejects"
serve db.test require "$GOOD"; curl -s localhost:8080/ask/hi >/dev/null
must "PostgreSQL says it is encrypted" "t|TLSv1.3" "$($Q -c "select ssl, version from pg_stat_ssl join pg_stat_activity using (pid) where application_name = 'twins' limit 1")"
stop
pg off restart
try "require, and the server has no TLS" db.test require "$GOOD" "does not offer TLS"
printf 'host all all 127.0.0.1/32 trust\nlocal all all trust\n' > pg/pg_hba.conf; pg off restart
try "prefer, and the server has no TLS" db.test prefer "$GOOD" hi
printf 'hostssl all all 127.0.0.1/32 scram-sha-256\nlocal all all trust\n' > pg/pg_hba.conf; pg on restart
for LEAN in ${LOOPS:-0 1}; do
  $Q < "$H/twins.sql" 2>/dev/null
  R=2; serve db.test require "$GOOD" || { echo "WRONG it does not start: $(tail -1 out)"; bad=1; continue; }
  # Large bodies while PostgreSQL stops reading now and then: every byte must still arrive, once and in order.
  ( for _ in 1 2 3 4 5 6 7 8; do kill -STOP $(pgrep -f "postgres: twins\|postgres: .*127.0.0.1" ) 2>/dev/null; sleep .4; kill -CONT $(pgrep -f "postgres: .*127.0.0.1") 2>/dev/null; sleep .5; done ) & SLOW=$!
  python3 "$H/big.py" 8 || bad=1; wait $SLOW
  python3 "$H/storm.py" "${SECS:-20}" "$Q -c" "kill -TERM $S" | tail -3 || bad=1
  sleep 3; kill -0 $S 2>/dev/null && { echo "WRONG still running after SIGTERM"; bad=1; kill -9 $S; }; wait $S; must "stopped cleanly (lean $LEAN)" 0 $?; grep -E "trap|panic|#" out | head -${TRACE:-0}
done
exit $bad
