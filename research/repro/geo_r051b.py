"""Round 51 remainder. Synthetic fixtures and exact arithmetic."""
from collections import Counter, defaultdict
from fractions import Fraction as Q
from itertools import combinations, permutations, product
from statistics import median


def subsets(s):
    return (p for n in range(len(s)+1) for p in combinations(s,n))


def best(items, score):
    result={k:score(k) for k in items}
    low=min(result.values())
    return low,[k for k,v in result.items() if v==low]


def boolean(d):
    rows=list(product((0,1),repeat=3))
    truth={tuple(map(int,k)) for k in ["001","010","011","110","111"]+(["101"] if d else [])}
    flip=lambda r,i:r[:i]+(1-r[i],)+r[i+1:]
    code=lambda r:"".join(map(str,r))
    falling=[(code(r),code(flip(r,i))) for r in rows for i in range(3)
             if not r[i] and r in truth and flip(r,i) not in truth]
    changes=[[(r in truth,flip(r,i) in truth) for r in rows] for i in range(3)]
    values=[(sum(a!=b for a,b in c),sum(not a and b for a,b in c)) for c in changes]
    assert all(a==2*b for a,b in values)
    return {35:falling,37:values}


def roads(d):
    slots=["A","ABC","C","CD","AB" if d else "A"]
    names="ABCDE"
    def match(options,extra=None,protected=False):
        a=["".join(p) for p in product(*(s+"-" for s in options))
           if (not protected or p[0]=="A") and all(p.count(k)<=1+(k==extra) for k in names)]
        value,choices=best(a,lambda p:p.count("-"))
        return 5-value,choices
    cap,base=match(slots)
    assert cap==len(set().union(*map(set,slots)))==4
    used=set()
    greed=[]
    for r in slots:
        k=min(set(r)-used,default="-")
        greed.append(k)
        used.add(k)
    removed=match([s.replace("C","") for s in slots])
    assert removed[0]==3
    gains={k:match(slots,k)[0]-cap for k in names}
    changes={}
    for i,s in enumerate(slots):
        for k in s:
            new=slots[:]
            new[i]=s.replace(k,"")
            changes[f"{i+1}{k}"]=cap-match(new)[0]
    return {41:[cap,base,"".join(greed),match(slots,protected=True)],
            43:[removed,[i+1 for i in range(5) if all(p[i]=="-" for p in removed[1])]],
            46:gains,49:changes}


def thresholds(d):
    x=[60,60,40,70,70,80+5*d,40,60,90,60]
    y=[1,0,0,1,1,0,0,1,1,1]
    ts=range(102)
    def errors(t,rows=range(10),labels=y):
        return sum(x[i]>=t and not labels[i] for i in rows),sum(x[i]<t and labels[i] for i in rows)
    ordinary=best(ts,lambda t:sum(errors(t)))
    weighted=best(ts,lambda t:errors(t)[0]+6*errors(t)[1])
    z=max(t for t in ts if errors(t)[1]==0)
    clean=best([t for t in ts if errors(t)[0]==0],lambda t:errors(t)[1])
    loo=[best(ts,lambda t:sum(errors(t,[i for i in range(10) if i!=j])))[1][0] for j in range(10)]
    mismatch=[j+1 for j,t in enumerate(loo) if (x[j]>=t)!=y[j]]
    corrected=y[:-1]+[0]
    revised=best(ts,lambda t:sum(errors(t,labels=corrected)))
    varied=[j+1 for j,xj in enumerate(x) if (xj>=ordinary[1][0])!=(xj>=revised[1][0])]
    ends=list(product(*[(v-3,v+3) for v in x]))
    worst={t:sum((v-3<t if label else v+3>=t) for v,label in zip(x,y)) for t in ts}
    assert all(n==max(sum((v>=t)!=label for v,label in zip(p,y)) for p in ends) for t,n in worst.items())
    reverse=best(ts,lambda t:sum((v<t)!=label for v,label in zip(x,y)))
    assert reverse==best(ts,lambda t:10-sum(errors(t)))
    return {51:[ordinary,errors(50),[sum(errors(ordinary[1][0],r)) for r in (range(2),range(2,10))]],
            52:[weighted,sorted(set(weighted[1])&set(ordinary[1]))],53:[z,errors(z),clean],
            56:[loo,mismatch],58:[revised,varied],59:[best(ts,worst.__getitem__),[(t,worst[t]) for t in ordinary[1]]],
            60:[reverse,10-sum(y),sum(y)]}


def calendar(d):
    x=[15,14,1,12,10+4*d,20,20,6,11,9,11,10]
    def summary(a):
        return Q(sum(a),len(a)),median(list(map(Q,a))),sorted(a)[(9*len(a)+9)//10-1]
    filtered=x[:5]+x[6:]
    def forecast(errors):
        return Q(sum(map(abs,errors)),len(errors)),max([0]+errors)
    prev=forecast([x[i]-x[i-1] for i in range(3,12)])
    smooth=forecast([x[i]-Q(sum(x[i-3:i]),3) for i in range(3,12)])
    backlog=[]
    current=0
    for a in x:
        current=max(0,current+a-12)
        backlog.append(current)
    assert backlog==[max([0]+[sum(v-12 for v in x[i:j]) for i in range(j)]) for j in range(1,13)]
    def window(a):
        n,opts=best(range(10),lambda i:-sum(a[i:i+3]))
        return -n,[i+1 for i in opts]
    def sse(a):
        return sum(v*v for v in a)-Q(sum(a)**2,len(a))
    split=[sse(x[:j])+sse(x[j:]) for j in range(3,10)]
    assert split==[sum((v-Q(sum(g),len(g)))**2 for g in (x[:j],x[j:]) for v in g) for j in range(3,10)]
    def exceed(t):
        runs="".join("1" if v>t else "0" for v in x).split("0")
        return sum(map(len,runs)),max(map(len,runs))
    limits=[next(t for t in range(max(x)+1) if exceed(t)[i]<=2) for i in (0,1)]
    assert limits==[sorted(x)[-3],max(min(x[i:i+3]) for i in range(10))]
    return {63:[summary(x),summary(filtered)],64:[prev,smooth],65:[backlog,[max(0,v-12) for v in x]],
            66:[window(x),window(x[:5]+[x[4]]+x[6:]),window(x[:5]+[Q(x[4]+x[6],2)]+x[6:])],
            67:split,70:[limits,[exceed(t-1) for t in limits]]}


def identifiers(d):
    rows=[(1,1),(5 if d else 1,2),(1,4),(2,4),(1,4),(2,1),(2,4),(1,3)]
    def predict(rows):
        counts=defaultdict(Counter)
        for a,b in rows:
            counts[a][b]+=1
        return sum(max(c.values()) for c in counts.values()),{a:sorted(b for b,v in c.items() if v==max(c.values()))
                for a,c in counts.items()}
    pairs=list(combinations(range(8),2))
    links={(a,b) for a,b in pairs if any(x==y for x,y in zip(rows[a],rows[b]))}
    components=[]
    remaining=set(range(8))
    while remaining:
        region={min(remaining)}
        while True:
            next_region=region|{b for a,b in links if a in region}|{a for a,b in links if b in region}
            if next_region==region:
                break
            region=next_region
        components.append(region)
        remaining-=region
    erroneous=[f"{a+1}{b+1}" for a,b in pairs if (a,b) not in links and any({a,b}<=r for r in components)]
    candidates=[sorted({v for j,(u,v) in enumerate(rows) if i!=j and a==u}) for i,(a,_) in enumerate(rows)]
    groups={a:sorted({b for u,b in rows if u==a}) for a,b in rows}
    bits=(max(map(len,groups.values()))-1).bit_length()
    labels=[format(groups[a].index(b),f"0{bits}b") for a,b in rows]
    assert all(rows[i][1]==rows[j][1] for i,j in pairs if rows[i][0]==rows[j][0] and labels[i]==labels[j])
    forward=predict(rows)
    return {73:[forward,predict([(b,a) for a,b in rows])],75:[[sorted(i+1 for i in r) for r in components],erroneous],
            76:[candidates,dict(sorted(Counter(map(len,candidates)).items()))],78:[bits,labels],
            79:[forward,sum(len(groups[a])==1 for a,b in rows)]}


def matrix(d):
    x=[[14,11,1+7*d,3],[6,15,13,5],[4,10,11,11]]
    rows=range(3)
    cols=range(4)
    row_tot=list(map(sum,x))
    col_tot=list(map(sum,zip(*x)))
    pairs=list(combinations(rows,2))
    corners=[(a,b,i,j) for a,b in pairs for i,j in combinations(cols,2)]
    extremes=[([j+1 for j,v in enumerate(r) if v==max(r)],[j+1 for j,v in enumerate(r) if v==min(r)]) for r in x]
    reversals=sum((x[a][i]-x[a][j])*(x[b][i]-x[b][j])<0 for a,b,i,j in corners)
    add=[[x[i][j]-x[i][0]-x[0][j]+x[0][0] for j in cols] for i in rows]
    prod=[[x[i][j]*x[0][0]-x[i][0]*x[0][j] for j in cols] for i in rows]
    left=sum(x[2][:3])
    above=x[0][3]+x[1][3]
    assert row_tot[2]-left==col_tot[3]-above==11
    weighted=[tuple(row_tot[i]+w*x[i][3] for i in rows) for w in range(10)]
    assert weighted==[tuple(sum(v*(w if j==3 else 1) for j,v in enumerate(r)) for r in x) for w in range(1,11)]
    diff=[Q(sum((x[a][j]-x[b][j])**2 for j in cols),2) for a,b in pairs]
    assert diff==[sum((v-Q(x[a][j]+x[b][j],2))**2 for j in cols for v in (x[a][j],x[b][j])) for a,b in pairs]
    round3=[int(Q(v,3)+Q(1,2)) for v in col_tot]
    ranks=[]
    for j in cols:
        values=[(row_tot[a]-row_tot[b],x[a][j]-x[b][j]) for a,b in pairs]
        ranks.append([sum(a*b<0 for a,b in values),sum(a!=0 and b==0 for a,b in values),sum(a==0 and b!=0 for a,b in values)])
    return {81:[extremes,col_tot,reversals,[i+1 for i,r in enumerate(x) if r[3]==min(r)]],82:add,
            84:[(row_tot[2],left),(col_tot[3],above),row_tot[2]+1-left],86:weighted,
            87:[prod,sum(v==0 for r in add for v in r),sum(v==0 for r in prod for v in r)],
            88:[diff,[abs(row_tot[a]-row_tot[b]) for a,b in pairs]],
            89:[round3,3*sum(round3),sum(col_tot),[divmod(v,3) for v in col_tot]],90:ranks}


def budgets(d):
    p=dict(zip("ABCDEF",[(2,17),(5+6*d,12),(9,11),(12,1),(13,5),(16,1)]))
    left={n:best([k for k,(x,_) in p.items() if x<=n],lambda k:p[k][1]) for n in (12,13,14)}
    right=best([k for k,(_,y) in p.items() if y<=1],lambda k:p[k][0])
    value=lambda k,w:p[k][0]+w*p[k][1]
    all_runs=[(best(p,lambda k:value(k,w)),best("ABDEF",lambda k:value(k,w))) for w in (0,1,2,4,8)]
    frontier=sorted({(x,y) for x,y in p.values() if not any(u<=x and v<=y and (u,v)!=(x,y) for u,v in p.values())})
    ratios=[Q(y-v,u-x) for (x,y),(u,v) in zip(frontier,frontier[1:])]
    return {93:left,94:[right,best(p,lambda k:value(k,1))],95:all_runs,100:[frontier,ratios]}


def acquisition(d):
    c=dict(zip("ABCDEF",map(set,["1235","124","36","246","235","156"])))
    t=dict(zip(c,[2,2,2,8,1+6*d,5]))
    u=set("123456")
    def selection(keys,required=u,n=1):
        return [p for p in subsets(tuple(keys)) if all(sum(a in c[k] for k in p)>=n for a in required)]
    def price(p):
        return sum(t[k] for k in p)
    base=best(selection(c),price)
    dual=best(selection(c,n=2),price)
    assert dual==best([p for p in selection(c) if all(set().union(*(c[k] for k in p if k!=j))>=u for j in p)],price)
    by_count=best(selection(c),lambda s:(len(s),price(s)))
    without=best(selection([k for k in c if t[k]<max(t.values())]),price)
    left="ABCDEF"
    deleted=[]
    while True:
        pair=next(((a,b) for a,b in permutations(left,2) if c[a]<=c[b] and t[b]<=t[a]),None)
        if pair is None:
            break
        a,b=pair
        left=left.replace(a,"")
        deleted.append((a,b,best(selection(left),price)))
    halves=[best(selection(c,set(a)),price) for a in ("123","456")]
    unions={tuple(sorted(set(p+q))) for p,q in product(halves[0][1],halves[1][1])}
    return {1:[base,by_count,without],6:dual,9:[base,deleted],
            10:[halves,[(p,price(p)-base[0]) for p in sorted(unions)]]}


def pipeline(d):
    graph=dict(zip(["SA","SB","AC","BC","AT","BT","CT","AB"],[8,8+7*d,1,2,4,5,2,3]))
    routes={}
    for n in range(4):
        for middle in permutations("ABC",n):
            path="S"+"".join(middle)+"T"
            edges=[a+b for a,b in zip(path,path[1:])]
            if all(e in graph for e in edges):
                routes[path]=sum(graph[e] for e in edges)
    return {14:[best([p for p in routes if ("C" in p)==v],routes.__getitem__) for v in (True,False)]}


ORDER=[35,37,41,43,46,49,51,52,53,56,58,59,60,63,64,65,66,67,70,73,75,76,78,79,81,82,84,86,87,88,89,90,93,94,95,100,1,6,9,10,14]
if __name__=="__main__":
    groups=(boolean,roads,thresholds,calendar,identifiers,matrix,budgets,acquisition,pipeline)
    output=[{k:v for f in groups for k,v in f(d).items()} for d in (0,1)]
    assert all(set(r)==set(ORDER) for r in output)
    for k in ORDER:
        print(f"V14-{k:03d} OK {[r[k] for r in output]}")
    print(f"PASS {len(ORDER)} PENDING []")
