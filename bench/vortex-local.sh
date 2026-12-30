# Local changes to vortex, so that it runs on this kernel and can also use a Unix socket. Run inside its checkout.
set -e
S=crates/vortex-server/src/server.rs
# 1. Ubuntu's 6.8 kernels from 6.8.0-135 refuse a valid IORING_REGISTER_PBUF_RING (Launchpad bug 2162843: the check on the
#    reserved field is inverted), so vortex stops at start. Each connection gets its own 4 KiB receive buffer instead of one
#    borrowed from a shared ring. Sending a nonzero reserved field also works, and was not measurably faster on /json.
perl -0pi -e '
s/    let buf_ring = ProvidedBufRing::new\(.*?\)\?;\n//s;
s/struct Connection \{\n/struct Connection {\n    recv_buf: Vec<u8>,\n/;
s/Some\(Connection \{\n/Some(Connection {\n                        recv_buf: vec![0u8; 4096],\n/;
s/multishot::prep_recv_buf_select_fixed\(\s*slot, buf_ring\.buf_size\(\), buf_ring\.bgid\(\),/multishot::prep_recv_fixed(\n                                slot, connections[si].as_mut().unwrap().recv_buf.as_mut_ptr(), 4096,/g;
s/let buf_id = multishot::buffer_id\(flags\)\.unwrap\(\);\s*let recv_data = buf_ring\.get_buf\(buf_id, len\);/let _ = flags;\n                    let recv_data: &[u8] = match &connections[si] { Some(c) => unsafe { std::slice::from_raw_parts(c.recv_buf.as_ptr(), len) }, None => continue };/;
s/\s*buf_ring\.return_buf\(buf_id\);//g;
' $S
! grep -q "buf_ring" $S
[ "$(grep -c 'recv_buf.as_mut_ptr' $S)" = 2 ]
# 2. DB_UNIX=/path/.s.PGSQL.5432 connects through that socket. After the handshake vortex only uses the descriptor.
perl -0pi -e 's/let stream = match TcpStream::connect_timeout\(&addr, Duration::from_secs\(5\)\) \{\n\s*Ok\(s\) => s,\n\s*Err\(e\) => \{ last_err = e; continue; \}\n\s*\};\n\n\s*if let Err\(e\) = stream\.set_nodelay\(true\) \{ last_err = e; continue; \}/let unix = std::env::var("DB_UNIX").ok();\n            let dialed = match &unix {\n                Some(p) => std::os::unix::net::UnixStream::connect(p).map(|s| unsafe { <TcpStream as std::os::fd::FromRawFd>::from_raw_fd(s.into_raw_fd()) }),\n                None => TcpStream::connect_timeout(&addr, Duration::from_secs(5)),\n            };\n            let stream = match dialed { Ok(s) => s, Err(e) => { last_err = e; continue; } };\n            if unix.is_none() { if let Err(e) = stream.set_nodelay(true) { last_err = e; continue; } }/g' crates/vortex-db/src/connection.rs
[ "$(grep -c DB_UNIX crates/vortex-db/src/connection.rs)" = 2 ]
