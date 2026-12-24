"""Round 52 reproduction using synthetic inputs and exact arithmetic."""
from collections import Counter, defaultdict, deque
from fractions import Fraction as Q
from itertools import combinations, permutations, product


def subsets(items):
    return (s for n in range(len(items)+1) for s in combinations(items,n))


def best(items, score):
    values={k:score(k) for k in items}
    value=min(values.values())
    return value,[k for k,v in values.items() if v==value]


def network(d):
    edge=dict(zip(("SA","SB","AC","BC","AT","BT","CT","AB"),(8,8+7*d,1,2,4,5,2,3)))
    lines={}
    for n in range(4):
        for visit in permutations("ABC",n):
            p="S"+"".join(visit)+"T"
            segments={a+b for a,b in zip(p,p[1:])}
            if segments<=edge.keys():
                lines[p]=segments
    def cost(p,weights=edge):
        return sum(weights[k] for k in lines[p])
    stops={k:best([p for p in lines if k not in lines[p]],cost) for k in edge}
    cuts=best([s for s in subsets(tuple(edge)) if all(set(s)&es for es in lines.values())],len)
    pairs=[(a,b) for a,b in combinations(lines,2) if lines[a].isdisjoint(lines[b])]
    total=lambda p:sum(map(cost,p))
    fixed=best([p for p in pairs if "SACT" in p],total)
    by_price={x:best(lines,lambda p:cost(p,edge|{"SB":x})) for x in range(19)}
    assert all(set(choices)==({"SBCT"} if x<7 else {"SACT","SBCT"} if x==7 else {"SACT"})
               for x,(_,choices) in by_price.items())
    discounted={k:best(lines,lambda p:cost(p,edge|{k:max(0,w-6)})) for k,w in edge.items()}
    potential={"S":0}
    for v in "ABCT":
        potential[v]=min(potential[k[0]]+w for k,w in edge.items() if k[1]==v)
    slack={k:potential[k[0]]+w-potential[k[1]] for k,w in edge.items()}
    assert min(slack.values())>=0 and potential["T"]==cost("SACT")
    return {15:[stops,cuts],16:[len(pairs),best(pairs,total),fixed],17:by_price,19:discounted,20:[potential,slack]}


def schedule(d):
    edges={"AB","AC","BD","CD"}|({"CB"} if d else set())
    durations=dict(zip("ABCD",(2+3*d,6,5,5)))
    orders=["".join(p) for p in permutations("ABCD")]
    legal=[p for p in orders if all(p.index(a)<p.index(b) for a,b in edges)]
    reach=edges.copy()
    for v in "ABCD":
        reach|={a+b for a,b in product("ABCD",repeat=2) if a+v in reach and v+b in reach}
    chains=["".join(t) for n in range(1,5) for t in permutations("ABCD",n)
            if all(a+b in reach for a,b in zip(t,t[1:]))]
    def cost(times):
        val,paths=best(chains,lambda p:-sum(times[k] for k in p))
        finish={}
        for v in legal[0]:
            finish[v]=times[v]+max((finish[a] for a in "ABCD" if a+v in edges),default=0)
        assert -val==max(finish.values())
        return -val,paths
    shortest={"DCBA":0}
    frontier=deque(shortest)
    while frontier:
        p=frontier.popleft()
        for i in range(3):
            q=p[:i]+p[i:i+2][::-1]+p[i+2:]
            if q not in shortest:
                shortest[q]=shortest[p]+1
                frontier.append(q)
    inversions={p:sum(a<b for a,b in combinations(p,2)) for p in legal}
    assert all(v==shortest[p] for p,v in inversions.items())
    erased=defaultdict(list)
    for p in legal:
        erased[p.replace("B","")].append(p)
    return {27:[cost(durations),{v:cost(durations|{v:durations[v]-1}) for v in durations}],
            28:inversions,30:dict(erased)}


def boolean(d):
    rows=["".join(p) for p in product("01",repeat=3)]
    names="ABC"
    active={"001","010","011","110","111"}|({"101"} if d else set())
    def decisive(row,cols):
        return len({r in active for r in rows if all(r[i]==row[i] for i in cols)})==1
    stats={}
    for order in permutations(range(3)):
        depth=[next(k for k in range(4) if decisive(r,order[:k])) for r in rows]
        stats["".join(names[i] for i in order)]=(Q(sum(depth),8),max(depth))
    edges=[(i,j) for i,j in combinations(range(8),2) if sum(a!=b for a,b in zip(rows[i],rows[j]))==1]
    tables=[p for p in product((0,1),repeat=8) if all(p[i]<=p[j] for i,j in edges)]
    assert len(tables)==20
    monotone=best([tuple(rows[i] for i,v in enumerate(table) if v!=(rows[i] in active)) for table in tables],len)
    terms={}
    for term in product("-01",repeat=3):
        covered={r for r in rows if all(a=="-" or a==b for a,b in zip(term,r))}
        if covered<=active:
            terms["".join(term)]=covered
    minimum=best([s for s in subsets(tuple(terms)) if set().union(*(terms[k] for k in s))==active],len)
    certificates={r:best([s for s in subsets(tuple(range(3))) if decisive(r,s)],len) for r in rows}
    return {36:stats,38:[len(tables),monotone],39:[len(terms),minimum],
            40:{r:[n,["".join(names[i] for i in c) for c in sups]] for r,(n,sups) in certificates.items()}}


def roads(d):
    slots=["A","ABC","C","CD","AB" if d else "A"]
    left="12345"
    right="ABCDE"
    possible=["".join(p) for p in product(*(s+"-" for s in slots))
              if len(set(p)-{"-"})==len(p)-p.count("-")]
    full=best(possible,lambda p:p.count("-"))
    locked=[best([p for p in possible if (p[2]=="C")==z],lambda p:p.count("-")) for z in (True,False)]
    deficit=best(subsets(tuple(left)),lambda s:len(set().union(*(set(slots[int(k)-1]) for k in s)))-len(s))
    assert full[0]==-deficit[0]==1
    shared=[(i+1,s) for i,s in enumerate(full[1][0]) if s!="-" and all(p[i]==s for p in full[1])]
    counts=defaultdict(list)
    for p in permutations(left):
        used=set()
        for i in p:
            opts=set(slots[int(i)-1])-used
            if opts:
                used.add(min(opts))
        counts[len(used)].append("".join(p))
    edges=[(i,k) for i,s in zip(left,slots) for k in s]
    covers=best([p for p in subsets(tuple(left+right)) if all(a in p or b in p for a,b in edges)],len)
    assert covers[0]==5-full[0]
    return {44:[(5-n,l) for n,l in locked],45:[-deficit[0],deficit[1]],47:[full[1],shared],
            48:dict(sorted(counts.items())),50:[len(edges),covers]}


def samples(d):
    rows=[(60,1),(60,0),(40,0),(70,1),(70,1),(80+5*d,0),(40,0),(60,1),(90,1),(60,1)]
    buckets={a:Counter(v for x,v in rows if x==a) for a in sorted({x for x,_ in rows})}
    minority={a:min(c[0],c[1]) for a,c in buckets.items()}
    free=min(sum(m[x]!=y for x,y in rows) for labels in product((0,1),repeat=len(buckets)) for m in [dict(zip(buckets,labels))])
    assert free==sum(minority.values())
    standard=best(range(102),lambda t:sum((a>=t)!=b for a,b in rows))
    intervals=[(l,h) for l in range(102) for h in range(l,102)
               if all(not ((x<l and y) or (x>=h and not y)) for x,y in rows)]
    assert set(intervals)==set(product(range(61),range(81+5*d,102)))
    amount,optimal=best(intervals,lambda p:sum(p[0]<=a<p[1] for a,b in rows))
    x=[15,14,1,12,10+4*d,20,20,6,11,9,11,10]
    top=sorted(x,reverse=True)[:3]
    assert sum(top)==max(map(sum,combinations(x,3)))
    actual=max(sum(x[i:i+3]) for i in range(10))
    return {54:[minority,free,standard],55:[amount,len(optimal),optimal[0],optimal[-1],
          [i+1 for i,(v,_) in enumerate(rows) if optimal[0][0]<=v<optimal[0][1]]],68:[top,sum(top),actual]}


def classifications(d):
    rows=[(1,1),(5 if d else 1,2),(1,4),(2,4),(1,4),(2,1),(2,4),(1,3)]
    groups={p:[i for i,v in enumerate(rows,1) if v==p] for p in sorted(set(rows))}
    def risk(data):
        return Q(sum(a==u and b!=v for (a,b),(u,v) in combinations(data,2)),len(data)*(len(data)-1)//2)
    before=risk(rows)
    after=[risk(rows+[r]) for r in rows]
    c,xy=Counter(a for a,b in rows),Counter(rows)
    assert after==[(before*28+c[a]-xy[a,b])/36 for a,b in rows]
    relation={(i,j) for i,j in product(range(8),repeat=2) if rows[i][0]==rows[j][0]}
    violations={}
    for a,b in combinations(range(8),2):
        if (a,b) in relation:
            left=relation-{(a,b),(b,a)}
            witnesses=[(i,j,k) for i,j,k in product(range(8),repeat=3) if (i,j) in left and (j,k) in left and (i,k) not in left]
            violations[f"{a+1}{b+1}"]=sorted({j+1 for i,j,k in witnesses})
    return {74:groups,77:[before,after,[x-before for x in after]],80:violations}


def matrix(d):
    original=[[14,11,1+7*d,3],[6,15,13,5],[4,10,11,11]]
    def high(m):
        return [(i,j) for i,j in product(range(3),range(4)) if m[i][j]==max(map(max,m))]
    tables=set()
    shifts={s:[] for s in (1,-1)}
    for sign,(a,b),(i,j) in product((1,-1),combinations(range(3),2),combinations(range(4),2)):
        m=[r[:] for r in original]
        for u,v,n in ((a,i,sign),(b,j,sign),(a,j,-sign),(b,i,-sign)):
            m[u][v]+=n
        assert min(map(min,m))>=0 and list(map(sum,m))==list(map(sum,original))
        assert list(map(sum,zip(*m)))==list(map(sum,zip(*original)))
        tables.add(tuple(map(tuple,m)))
        if high(m)!=high(original):
            shifts[sign].append(((a,b,i,j),high(m)))
    return {85:[len(tables),high(original),shifts]}


def budget(d):
    points=dict(zip("ABCDEF",[(2,17),(5+6*d,12),(9,11),(12,1),(13,5),(16,1)]))
    crossing={a+b:Q(points[b][0]-points[a][0],points[a][1]-points[b][1]) if points[a][1]!=points[b][1] else None
              for a,b in combinations(points,2)}
    def score(k,w):
        x,y=points[k]
        return x+w*y
    breaks=sorted({Q(0)}|{v for v in crossing.values() if v is not None and v>=0})
    limits={}
    for k,(x,y) in points.items():
        lo=max([Q(0)]+[Q(a-x,y-b) for a,b in points.values() if y<b])
        hi=min([Q(a-x,y-b) for a,b in points.values() if y>b],default=None)
        if not any(b==y and a<x for a,b in points.values()) and (hi is None or lo<=hi):
            limits[k]=(lo,hi)
    for w in breaks+[(a+b)/2 for a,b in zip(breaks,breaks[1:])]+[breaks[-1]+1]:
        assert best(points,lambda k:score(k,w))[1]==[k for k,(a,b) in limits.items() if a<=w and (b is None or w<=b)]
    frontier=[k for k,(x,y) in points.items() if not any(a<=x and b<=y and (a,b)!=(x,y) for a,b in points.values())]
    weights=(0,1,6)
    optimum=[best(points,lambda k:score(k,w)) for w in weights]
    regret={k:[score(k,w)-m for w,(m,_) in zip(weights,optimum)] for k in points}
    pairs=[a+b for a,b in product(points,repeat=2) if points[a][0]+points[b][0]<=26]
    output=lambda p:sum(points[k][1] for k in p)
    initial=best(points,lambda k:score(k,1))
    edits={(k,e):best(points,lambda p:score(p,1)+(e if p==k else 0)) for k,e in product(points,(-1,1))}
    return {91:[crossing,limits,best([k for k,p in points.items() if p[1]<=3],lambda k:points[k][0])],
            96:[optimum,regret,best(regret,lambda k:max(regret[k]))],97:[frontier,[k for k in frontier if k not in limits]],
            98:[len(pairs),best(pairs,output),best([p for p in pairs if p[0]==p[1]],output),
                best([p for p in pairs if p[0]!=p[1]],output)],
            99:[initial,{k:v for k,v in edits.items() if v[1]!=initial[1]}]}


ORDER=[15,16,17,19,27,28,30,36,39,40,45,47,48,54,55,68,74,77,80,85,96,98,99,20,38,44,50,91,97]
if __name__=="__main__":
    groups=(network,schedule,boolean,roads,samples,classifications,matrix,budget)
    results=[{k:v for f in groups for k,v in f(d).items()} for d in (0,1)]
    assert all(set(r)==set(ORDER) for r in results)
    for k in ORDER:
        print(f"V14-{k:03d} OK {[r[k] for r in results]}")
    print(f"PASS {len(ORDER)} PENDING []")
