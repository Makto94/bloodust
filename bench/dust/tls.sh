#!/usr/bin/env bash
# `dust` in front of a PostgreSQL on this machine whose certificate nobody signed, as the packages of Debian and Ubuntu set it up, and of
# one that a private authority signed. Usage: tls.sh PROGRAM (a build of dustlab). Needs root, openssl and PostgreSQL 18.
set -u
P=$(realpath "$1"); D=$(mktemp -d); B=${PGBIN:-/usr/lib/postgresql/18/bin}; PORT=5498; bad=0; S=
grep -q db.test /etc/hosts || echo "127.0.0.1 db.test other.test" >> /etc/hosts
clean() { [ -n "$S" ] && kill -9 "$S" 2>/dev/null; su postgres -c "$B/pg_ctl -D $D/pg -m immediate stop" >/dev/null 2>&1; cd /; rm -rf "$D"; }
trap clean EXIT; trap "exit 1" INT TERM; cd "$D" || exit 1
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -keyout own.key -out own.pem -days 30 -subj "/CN=$(hostname)" 2>/dev/null
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -keyout ca.key -out ca.pem -days 30 -subj "/CN=ours" 2>/dev/null
openssl req -new -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -keyout db.key -out db.csr -subj "/CN=db.test" 2>/dev/null
printf 'subjectAltName=DNS:db.test\nbasicConstraints=CA:FALSE\n' > ext; openssl x509 -req -in db.csr -CA ca.pem -CAkey ca.key -CAcreateserial -days 30 -extfile ext -out db.pem 2>/dev/null
chmod 755 "$D"; mkdir pg; chown postgres pg ./*.key; chmod 600 ./*.key; su postgres -c "$B/initdb -D $D/pg -A trust >/dev/null"
pg() { su postgres -c "$B/pg_ctl -D $D/pg -l $D/pg/log -w -t 20 -o '-p $PORT -k $D/pg -c ssl=on -c ssl_cert_file=$D/$1.pem -c ssl_key_file=$D/$1.key -c fsync=off' $2" >/dev/null; }
# try WHAT HOST SSLMODE CERTIFICATES WANTED: it starts, does its migrations and a job, or says WANTED.
try() {
  DATABASE_URL="postgres://postgres@$2:$PORT/postgres${3:+?sslmode=$3}" SECRET=$(printf 's%.0s' $(seq 40)) PORT=8080 ROOTS_PEM="$4" "$P" 2> out & S=$!; got=refused
  for _ in $(seq 60); do curl -fsS -o /dev/null localhost:8080/up 2>/dev/null && { got=up; break; }; kill -0 $S 2>/dev/null || break; sleep .1; done
  if [ $got = up ]; then
    curl -s -o /dev/null -X POST localhost:8080/job/job/$RANDOM; for _ in $(seq 40); do [ "$(su postgres -c "psql -qtAX -h $D/pg -p $PORT -c 'select count(*) from dust_job'")" = 0 ] && { got=job; break; }; sleep .1; done
  fi
  kill $S 2>/dev/null; wait $S 2>/dev/null; S=
  if [ $got = refused ] && grep -q "$5" out; then got=$5; fi
  if [ "$got" = "$5" ]; then echo "ok    $1"; else echo "WRONG $1: wanted $5, got $got"; bad=1; fi; [ $got = job ] || echo "      $(tail -1 out | cut -c1-330)"
}
pg own start || { echo "PostgreSQL does not start on port $PORT"; exit 1; }
try "no sslmode, on this machine" 127.0.0.1 "" "" job
try "prefer, on this machine" localhost prefer "" job
try "require checks the certificate, and says the way out" 127.0.0.1 require "" "sslmode=disable"
pg db restart
try "a private authority that is trusted" db.test verify-full "$(cat ca.pem)" job
try "a private authority that is not" db.test verify-full "" "roots_pem"
exit $bad
