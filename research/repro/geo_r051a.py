"""Independent calculations for the first 30 questions of round 51."""
from collections import Counter
from fractions import Fraction as Q
from itertools import combinations, permutations, product


def subsets(items):
    return (s for n in range(len(items)+1) for s in combinations(items,n))


def best(items, score):
    values={k:score(k) for k in items}
    value=min(values.values())
    return value,[k for k,v in values.items() if v==value]


def sources(d):
    covers=dict(zip("ABCDEF",map(set,["1235","124","36","246","235","156"])))
    costs=dict(zip(covers,[2,2,2,8,1+6*d,5]))
    universe=set("123456")
    choices=list(subsets(tuple(covers)))
    unions={s:set().union(*(covers[k] for k in s)) for s in choices}
    def solve(target=universe,price=costs,omit=None):
        exact=best([s for s in choices if target<=unions[s] and omit not in s],lambda s:sum(price[k] for k in s))
        states={frozenset():0}
        for k,c in covers.items():
            if k==omit:
                continue
            for seen,cost in list(states.items()):
                pool=seen|c
                states[pool]=min(states.get(pool,float("inf")),cost+price[k])
        assert exact[0]==min(v for k,v in states.items() if target<=k)
        return exact
    def greedy(ratio):
        left=universe.copy()
        used=[]
        while left:
            k=min(covers,key=lambda k:(-Q(len(covers[k]&left),costs[k] if ratio else 1),k))
            used.append(k)
            left-=covers[k]
        return "".join(used),sum(costs[k] for k in used)
    optimum=solve()
    forbid=solve(omit="F")
    omit6=solve(universe-{"6"})
    edits={k:solve(price=costs|{k:costs[k]+4}) for k in covers}
    count=best([s for s in choices if len(s)<=2],lambda s:(-len(unions[s]),sum(costs[k] for k in s)))
    return {2:[greedy(False),optimum],3:[greedy(True),optimum],4:[forbid,forbid[0]-optimum[0]],5:count,
            7:[omit6,optimum[0]-omit6[0],["6" in unions[s] for s in omit6[1]]],
            8:{k:[value-optimum[0],s] for k,(value,s) in edits.items()}}


def pipeline(d):
    weights=dict(zip(("SA","SB","AC","BC","AT","BT","CT","AB"),(8,8+7*d,1,2,4,5,2,3)))
    paths={}
    for n in range(4):
        for internal in permutations("ABC",n):
            p="S"+"".join(internal)+"T"
            edges={a+b for a,b in zip(p,p[1:])}
            if edges<=weights.keys():
                paths[p]=edges
    costs={p:sum(weights[k] for k in edges) for p,edges in paths.items()}
    unrestricted=best(paths,costs.__getitem__)
    dist={"S":0}
    for v in "ABCT":
        dist[v]=min(dist[e[0]]+c for e,c in weights.items() if e[1]==v)
    assert dist["T"]==unrestricted[0]
    p="S"
    while not p.endswith("T"):
        p+=min((c,k[1]) for k,c in weights.items() if k[0]==p[-1])[1]
    stopped=best([p for p,e in paths.items() if "SB" not in e],costs.__getitem__)
    cost6=best(paths,lambda p:costs[p]+6*(len(p)-2))
    first_change=next(n for n in range(1,7) if best(paths,lambda p:costs[p]+n*(len(p)-2))[1]!=unrestricted[1])
    first_loss=next(n for n in range(1,7) if not set(best(paths,lambda p:costs[p]+n*(len(p)-2))[1])&set(unrestricted[1]))
    return {11:[costs,unrestricted,best([p for p in paths if len(p)==3],costs.__getitem__),
                best([p for p,e in paths.items() if not {"AC","BC"}&e],costs.__getitem__)],
            12:[p,costs[p],costs[p]-unrestricted[0]],13:[stopped,stopped[0]-unrestricted[0]],
            18:[unrestricted[0]+6*(len(unrestricted[1][0])-2),cost6,first_change,first_loss]}


def schedules(d):
    initial={"AB","AC","BD","CD"}|({"CB"} if d else set())
    durations=dict(zip("ABCD",(2+3*d,6,5,5)))
    all_orders=["".join(p) for p in permutations("ABCD")]
    def allowed(edges):
        return [p for p in all_orders if all(p.index(a)<p.index(b) for a,b in edges)]
    legal=allowed(initial)
    by_order=[[p for p in legal if q in p] for q in ("BC","CB")]
    by_order.append([p for p in legal if "BC" not in p and "CB" not in p])
    extra=sorted(set(allowed(initial-{"AC"}))-set(legal))
    swaps=[(p,p[:i]+p[i:i+2][::-1]+p[i+2:]) for p in legal for i in range(3)]
    swaps=[(a,b) for a,b in swaps if a<b and b in legal]
    reach=initial.copy()
    for k in "ABCD":
        reach|={a+b for a,b in product("ABCD",repeat=2) if a+k in reach and k+b in reach}
    assert {a+b for a,b in combinations("ABCD",2) if not {a+b,b+a}&reach}=={
        "".join(sorted(v for v,z in zip(a,b) if v!=z)) for a,b in swaps}
    begin={}
    for v in legal[0]:
        begin[v]=max((begin[u]+durations[u] for u in "ABCD" if u+v in initial),default=0)
    timely=max(begin[v]+durations[v] for v in "ABCD")
    chains=["".join(p) for n in range(1,5) for p in permutations("ABCD",n)
            if all(a+b in reach for a,b in zip(p,p[1:]))]
    assert timely==-best(chains,lambda p:-sum(durations[v] for v in p))[0]
    additions={a+b:len(allowed(initial|{a+b})) for a,b in permutations("ABCD",2) if a+b not in initial}
    assert all((n==0)==(k[::-1] in reach) and (n==len(legal))==(k in reach) for k,n in additions.items())
    return {21:[legal,[p for p in legal if p.index("B")<p.index("C")],[p for p in legal if p.index("D")<p.index("C")]],
            22:by_order,23:[allowed(initial-{"AC"}),extra],24:[swaps,sorted(reach)],
            25:{p:p[p.index("D")+1:] for p in legal},26:[begin,timely,sum(durations.values())],29:additions}


def rules(d):
    rows=["".join(p) for p in product("01",repeat=3)]
    actual={"001","010","011","110","111"}|({"101"} if d else set())
    hypotheses=[{r for r in rows if r[:2]=="11"},{r for r in rows if r.count("1")>=2},{"111"}]
    def errors(pred,truth=actual):
        return sorted(pred-truth),sorted(truth-pred)
    excluded={r for r in rows if r[2]=="0"}
    required={r for r in rows if r[0]=="1"}
    pairs={r[:2]:"".join(str(int(r[:2]+v in actual)) for v in "01") for r in rows}
    damaged=[r for r in rows if (r in actual)!=(r[:2]+"0" in actual)]
    assert len(damaged)==sum(len(set(value))==2 for value in pairs.values())
    return {31:[errors(hypotheses[0]),sorted(excluded),sorted(excluded&actual),
                errors(hypotheses[0]-excluded,actual-excluded)],
            32:errors(required),33:[errors(p) for p in hypotheses[1:]],34:[pairs,damaged]}


def road_and_threshold(d):
    options=["A","ABC","C","CD","AB" if d else "A"]
    order=sorted(range(5),key=lambda i:(len(options[i]),i))
    def greedy(order):
        used=set()
        matched={}
        for i in order:
            s=min(set(options[i])-used,default="-")
            matched[i]=s
            used.add(s)
        return "".join(matched[i] for i in range(5))
    low=best(["".join(p) for p in product(*(s+"-" for s in options))
              if len(set(p)-{"-"})==len(p)-p.count("-")],lambda p:p.count("-"))
    assert 5-low[0]==4 and len(set().union(*map(set,options)))==4
    samples=[(60,1),(60,0),(40,0),(70,1),(70,1),(80+5*d,0),(40,0),(60,1),(90,1),(60,1)]
    delta={}
    for t in sorted({x for x,_ in samples}):
        before=[x>=t for x,z in samples]
        after=[x>t for x,z in samples]
        delta[t]=(sum(a!=b for a,b in zip(before,after)),sum((b==z)-(a==z) for a,b,(x,z) in zip(before,after,samples)))
        assert delta[t]==(sum(x==t for x,z in samples),sum(1-2*z for x,z in samples if x==t))
    return {42:[[i+1 for i in order],greedy(order),greedy(range(5)),low[1]],57:delta}


def calendar_and_ids(d):
    periods=[15,14,1,12,10+4*d,20,20,6,11,9,11,10]
    peak,at=best(range(10),lambda i:-sum(periods[i:i+3]))
    avg=Q(sum(periods),4)
    def stats(values):
        runs="".join("1" if v else "0" for v in values).split("0")
        return max(map(len,runs)),sum(map(len,runs))
    initial=[[sum(periods[j:j+3]) for j in range(i,10,3)] for i in range(3)]
    rows=[(1,1),(5 if d else 1,2),(1,4),(2,4),(1,4),(2,1),(2,4),(1,3)]
    def pair_counts(keys):
        result={k:[] for k in ("00","01","10","11")}
        for i,j in combinations(range(8),2):
            code=str(int(keys[i]==keys[j]))+str(int(rows[i][1]==rows[j][1]))
            result[code].append(f"{i+1}{j+1}")
        choose=lambda x:x*(x-1)//2
        common=sum(map(choose,Counter(zip(keys,[b for _,b in rows])).values()))
        assert len(result["11"])==common
        assert len(result["10"])==sum(map(choose,Counter(keys).values()))-common
        return result
    ordinary=pair_counts([a for a,_ in rows])
    refined=pair_counts([(a,b%2) for a,b in rows])
    options={a:sorted({b for v,b in rows if v==a}) for a in sorted({v for v,_ in rows})}
    unique=[i for i,(a,_) in enumerate(rows,1) if len(options[a])==1]
    return {61:[-peak,[i+1 for i in at],avg,-peak-avg,[i+1 for i,x in enumerate(periods) if x<7]],
            62:[stats([v>12 for v in periods]),stats([v>=12 for v in periods])],
            69:[initial,list(map(max,initial)),-peak,[i+1 for i in at]],71:[ordinary,refined],72:[options,unique]}


def interactions(d):
    matrix=[[14,11,1+7*d,3],[6,15,13,5],[4,10,11,11]]
    cells={(a,b,i,j):matrix[a][i]+matrix[b][j]-matrix[a][j]-matrix[b][i] for a,b in combinations(range(3),2)
           for i,j in combinations(range(4),2)}
    wide=best(cells,lambda k:-abs(cells[k]))
    near=best([k for k in cells if k[1]-k[0]==k[3]-k[2]==1],lambda k:-abs(cells[k]))
    assert -wide[0]==max(max(diff)-min(diff) for a,b in combinations(matrix,2)
                         for diff in [[x-y for x,y in zip(a,b)]])
    points=dict(zip("ABCDEF",[(2,17),(5+6*d,12),(9,11),(12,1),(13,5),(16,1)]))
    dominance={k:[p for p,(a,b) in points.items() if (a,b)!=(x,y) and a<=x and b<=y] for k,(x,y) in points.items()}
    return {83:[wide,near],92:[[k for k,v in dominance.items() if not v],dominance]}


ORDER=[22,25,31,32,33,42,57,61,62,69,71,72,83,92,2,3,4,5,7,8,11,12,13,18,21,23,24,26,29,34]
if __name__=="__main__":
    checks=(sources,pipeline,schedules,rules,road_and_threshold,calendar_and_ids,interactions)
    results=[{k:v for f in checks for k,v in f(d).items()} for d in (0,1)]
    assert all(set(r)==set(ORDER) for r in results)
    for k in ORDER:
        print(f"V14-{k:03d} OK {[r[k] for r in results]}")
    print(f"PASS {len(ORDER)} PENDING []")
