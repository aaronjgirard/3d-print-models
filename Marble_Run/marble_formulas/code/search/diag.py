## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
from search import *
import collections
cnt=collections.Counter(); best=[]
for m in (-6,-5,-4,-3,4,5,6,7,8):
    for A in range(40,76,4):
        for B in range(10,45,3):
            if A+B>92 or A+B<64 or abs(A-B)<27.5: continue
            for N in (4,5):
                e=evaluate(m,A,B,N,step=4.0)
                loops=abs(m)*B>A
                ok=(e['sep']>=22, e['turn']>=15, 4.6<=e['slope']<=9.5, loops)
                cnt[ok]+=1
                if ok[0] and ok[2]: best.append((e['turn'],loops,m,A,B,N,e['L'],e['slope'],e['sep']))
print(cnt.most_common(8))
best.sort(reverse=True)
for b in best[:8]: print(b)
