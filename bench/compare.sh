#!/usr/bin/env bash
# BlooDust against vortex and axum + tokio-postgres, same machine, same PostgreSQL, same load.
#   ./compare.sh up | build | round N arm... | checks arm | down
# Cores: 0-1 server, 2-3 PostgreSQL, 4-5 wrk. Linux x86-64 with 6 cores, root, podman.
# First run run/setup.sh of https://github.com/Makto94/blood-vs-rust and set RIVALS to its work folder: it holds the images
# bvr-tools and bvr-pg and the axum binary. vortex: build it from its repository with vortex-local.sh applied, as localhost/vortex:local.
set -euo pipefail
D=$(cd "$(dirname "$0")" && pwd); RUN=$D/run; B=${RIVALS:?the work folder of blood-vs-rust}; IMG=localhost/bvr-tools:1
SOCK="-v $D/sock:/var/run/postgresql"; SECS=${SECS:-5}; CONNS=${CONNS:-256}
U=benchmarkdbuser:benchmarkdbpass
cg() { echo "/sys/fs/cgroup$(cut -d: -f3 "/proc/$(podman inspect -f '{{.State.Pid}}' "$1")/cgroup" | sed 's#/container$##')"; }
usage() { awk '/usage_usec/{print $2}' "$1/cpu.stat"; }
sql() { podman exec bloodust-pg psql -U benchmarkdbuser -d hello_world -Atc "$1"; }
wrk() { timeout 40 podman exec bloodust-wrk wrk -t2 "-c$CONNS" "-d$1" --timeout 8 -s /run-dir/report.lua "http://127.0.0.1:$PORT$2" -- 1 | grep '^CSV '; }
stop() { podman rm -f -t 0 bloodust-app >/dev/null 2>&1 || true; }
start() { # image command podman-args...
  local img=$1 cmd=$2; shift 2; stop
  podman run -d --name bloodust-app --network container:bloodust-pg --cpuset-cpus "${CPUS:-0,1}" --memory 2g --ulimit nofile=65536 --ulimit memlock=-1 $SOCK "$@" "$img" $cmd >/dev/null
  PID=$(podman inspect -f '{{.State.Pid}}' bloodust-app)
  for _ in $(seq 60); do nsenter -t "$PID" -n curl -fsS -m 2 -o /dev/null "http://127.0.0.1:$PORT${READY:-/json}" 2>/dev/null && return 0; sleep .1; done
  podman logs bloodust-app; return 1
}
dust() { READY=/json; PORT=8080; start $IMG "/b/${BIN:-dust}" -v "$D/bin:/b:ro" -e PGHOST="$1" -e PORT=8080 -e REACTORS=2 -e LINKS="${LINKS:-1}" -e NAP_STEP_NS="${NAP_STEP_NS:-8000}" -e NAP_MAX_NS="${NAP_MAX_NS:-200000}" "${@:2}"; }
vortex() { READY=/json; PORT=8080; start localhost/vortex:local "" --security-opt seccomp=unconfined --entrypoint /usr/local/bin/vortex -e VORTEX_WORKERS=2 -e VORTEX_SQPOLL="$1" -e DB_POOL_SIZE="$2" -e DB_HOST=127.0.0.1 "${@:3}"; }
arm() { case $1 in
  dust_tcp) dust 127.0.0.1 ;;
  dust_unix) dust /var/run/postgresql ;;
  dust_tcp_uring) dust 127.0.0.1 --security-opt seccomp=unconfined ;;
  dust_unix_uring) dust /var/run/postgresql --security-opt seccomp=unconfined ;;
  lean_tcp_uring) dust 127.0.0.1 --security-opt seccomp=unconfined -e LEAN=1 ;;
  lean_unix_uring) dust /var/run/postgresql --security-opt seccomp=unconfined -e LEAN=1 ;;
  cost_tcp|cost_lean) READY=/up; PORT=8080; start $IMG /b/cost -v "$D/bin:/b:ro" --security-opt seccomp=unconfined -e PORT=8080 -e LEAN=$([ "$1" = cost_lean ] && echo 1 || echo 0) -e "SECRET=$(head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n')" -e "DATABASE_URL=postgres://$U@127.0.0.1/hello_world?sslmode=disable" ;;
  dust_tcp_l*) LINKS=${1#dust_tcp_l} dust 127.0.0.1 ;;
  vortex_unix_*) vortex 0 "${1#vortex_unix_}" -e DB_UNIX=/var/run/postgresql/.s.PGSQL.5432 ;;
  vortex_sq_*) vortex 1 "${1#vortex_sq_}" ;;
  vortex_*) vortex 0 "${1#vortex_}" ;;
  axum_unix) READY=/db; PORT=8000; start $IMG /b/axum-pg -v "$B/bin:/b:ro" -e POSTGRES_URL="postgres://$U@%2Fvar%2Frun%2Fpostgresql/hello_world" -e POSTGRES_MIN_POOL_SIZE=56 -e POSTGRES_MAX_POOL_SIZE=56 ;;
  axum_tcp) READY=/db; PORT=8000; start $IMG /b/axum-pg -v "$B/bin:/b:ro" -e POSTGRES_URL="postgres://$U@127.0.0.1/hello_world" -e POSTGRES_MIN_POOL_SIZE=56 -e POSTGRES_MAX_POOL_SIZE=56 ;;
  pool_unix) READY=/db; PORT=8000; start $IMG /b/axum-pg-pool -v "$B/bin:/b:ro" -e POSTGRES_URL="postgres://$U@%2Fvar%2Frun%2Fpostgresql/hello_world" -e POSTGRES_MIN_POOL_SIZE=56 -e POSTGRES_MAX_POOL_SIZE=56 ;;
  pool_tcp) READY=/db; PORT=8000; start $IMG /b/axum-pg-pool -v "$B/bin:/b:ro" -e POSTGRES_URL="postgres://$U@127.0.0.1/hello_world" -e POSTGRES_MIN_POOL_SIZE=56 -e POSTGRES_MAX_POOL_SIZE=56 ;;
  blood_tcp) READY=/db; PORT=8000; start $IMG "/b/tfb-blood db" -v "$B/bin:/b:ro" -e SHARDS=2 -e WORKERS=16 -e POOL=32 -e POSTGRES_URL="postgres://$U@127.0.0.1/hello_world?sslmode=disable" ;;
  json) READY=/json; PORT=8000; start $IMG "/b/tfb-blood web" -v "$B/bin:/b:ro" -e SHARDS=2 ;;
esac; }
measure() { # arm round
  local path=${URL:-/db} a0 a1 p0 p1 out ag pgg; [ "$1" = json ] && path=/json
  arm "$1"; wrk 2s "$path" >/dev/null
  ag=$(cg bloodust-app); pgg=$(cg bloodust-pg)
  a0=$(usage "$ag"); p0=$(usage "$pgg"); out=$(wrk ${SECS}s "$path"); a1=$(usage "$ag"); p1=$(usage "$pgg")
  set -- "$1" "$2" ${out#CSV }
  awk -v v="$1" -v r="$2" -v n="$3" -v d="$4" -v p50="$5" -v p99="$6" -v e="$7" -v a=$((a1-a0)) -v p=$((p1-p0)) -v path="$path" 'BEGIN{printf "round=%s arm=%s path=%s rps=%d app_us=%.1f pg_us=%.1f app_cores=%.2f pg_cores=%.2f p50=%s p99=%s errors=%s\n",r,v,path,n/d*1e6,a/n,p/n,a/d,p/d,p50,p99,e}'
  stop
}
case $1 in
up)
  for c in app wrk pg; do podman rm -f -t 0 bloodust-$c >/dev/null 2>&1 || true; done; mkdir -p "$D/sock"
  podman run -d --name bloodust-pg --network none --cpuset-cpus 2,3 --memory 2g --shm-size 512m $SOCK -e POSTGRES_HOST_AUTH_METHOD=trust localhost/bvr-pg:1 >/dev/null
  for _ in $(seq 60); do podman exec bloodust-pg pg_isready -q -h 127.0.0.1 -U benchmarkdbuser -d hello_world && break; sleep .5; done
  podman exec bloodust-pg sh -c 'printf "local all all trust\nhost all all 127.0.0.1/32 trust\n" > /var/lib/postgresql/18/docker/pg_hba.conf'; podman kill -s HUP bloodust-pg >/dev/null; sleep 1
  sql "select count(*), current_setting('server_version') from world"; sql "select id, randomnumber from world" > "$D/table.txt"
  podman run -d --name bloodust-wrk --network container:bloodust-pg --cpuset-cpus 4,5 --ulimit nofile=65536 -v $RUN:/run-dir:ro $IMG sleep infinity >/dev/null ;;
build)
  [ -d "$D/toolchain" ] || cp -a "$B/toolchain" "$D/toolchain"; C=$B/cache/bloodust; mkdir -p "$D/bin" "$C"
  timeout 230 podman run --rm --name bloodust-build --cpuset-cpus 0-4 -v "$D:/w" -v "$D/..:/src" -v "$C:/cache" -w /src -e BLOOD_CC=clang -e BLOOD_CACHE_DIR=/cache ${NATIVE:+-e BLOOD_CPU=native} $IMG sh -c "export PATH=/w/toolchain:\$PATH; blood build --release --lto thin -o /w/bin/${OUT:-dust} ${PROGRAM:-bench}.main" </dev/null ;;
round) r=$2; shift 2; V=("$@"); n=${#V[@]}; for i in $(seq 0 $((n-1))); do measure "${V[$(((i+r-1)%n))]}" "$r"; done ;;
checks) arm "$2"; sql "select id, randomnumber from world" > "$D/table.txt"; timeout 90 nsenter -t $PID -n python3 -I "$RUN/check.py" "$D/table.txt" || true; stop ;;
down) for c in app wrk pg; do podman rm -f -t 0 bloodust-$c >/dev/null 2>&1 || true; done; rm -rf "$D/sock" ;;
esac
