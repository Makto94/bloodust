import re,sys,statistics as st,collections
R=collections.defaultdict(dict); term={}
L=[]
for l in open(sys.argv[1]):
    d=dict(x.split('=',1) for x in l.split() if '=' in x)
    if 'arm' in d and ' strict ' in l: d['arm']+='_strict'
    if 'arm' in d: L.append(d)
for i,d in enumerate(L):
    if d['arm']!='json': R[(d['path'],d['round'])][d['arm']]=d; continue
    # The thermometer belongs to the test that ran around it.
    for near in L[i-1:i]+L[i+1:i+2]:
        if near['round']==d['round'] and near['path']!='/json': term[(near['path'],d['round'])]=float(d['rps'])
def gm(a): return st.median(a)
for p in dict.fromkeys(k[0] for k in R):
    rs=[r for (q,r) in R if q==p]; print(p,'rounds',len(rs),'thermometer',[int(term.get((p,r),0)) for r in rs])
    arms=list(R[(p,rs[0])])
    for a in sorted(arms):
        x=[R[(p,r)][a] for r in rs if a in R[(p,r)]]
        print('  %-16s'%a,'rps %7d'%gm([float(d['rps']) for d in x]),'min %d max %d'%(min(float(d['rps']) for d in x),max(float(d['rps']) for d in x)),'app_us %.1f pg_us %.1f p50 %.2f p99 %.1f err %d'%(gm([float(d['app_us']) for d in x]),gm([float(d['pg_us']) for d in x]),gm([float(d['p50']) for d in x])/1000,gm([float(d['p99']) for d in x])/1000,sum(int(d['errors']) for d in x)))
    for a,b in (('dust_unix_uring','vortex_unix_7'),('dust_unix_uring','axum_unix'),('dust_tcp_uring','vortex_7'),('dust_tcp_uring','axum_tcp'),('dust_unix','axum_unix'),('dust_unix_uring_strict','axum_unix'),('dust_tcp_uring_strict','axum_tcp'),('dust_tcp_uring','blood_tcp'),('dust_tcp_uring','pool_tcp'),
      ('lean_unix_uring','vortex_unix_7'),('lean_unix_uring','axum_unix'),('lean_tcp_uring','axum_tcp'),('lean_unix_uring_strict','axum_unix'),('lean_tcp_uring_strict','axum_tcp'),('lean_tcp_uring','blood_tcp'),
      ('dust_unix_uring','v011_unix_uring'),('dust_tcp_uring','v011_tcp_uring'),('lean_unix_uring','v011_unix_uring'),('lean_tcp_uring','v011_tcp_uring'),('dust_tcp_uring_strict','blood_tcp'),('lean_tcp_uring_strict','blood_tcp'),('cost_tcp','dust_tcp_uring'),('cost_lean','lean_tcp_uring')):
        q=[float(R[(p,r)][a]['rps'])/float(R[(p,r)][b]['rps']) for r in rs if a in R[(p,r)] and b in R[(p,r)]]
        if q: print('   %s / %s = %.2f (%.2f-%.2f)'%(a,b,gm(q),min(q),max(q)))
