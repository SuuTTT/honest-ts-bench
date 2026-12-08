"""Rebuttal sensitivity checks on the frozen P07 record (audit.json @ 4ed2656). Definitions as main.tex Eq.(1)."""
import json, itertools, statistics as st, sys
from collections import Counter, defaultdict
try:
    from scipy import stats
except ImportError:
    stats = None
D = json.load(open(sys.argv[1])); R = D["results"]
canon = lambda x: "config" not in x and "ablation" not in x
def build(recs):
    C = {}
    for x in recs: C[(x["model"], x["dataset"], x["pred_len"])] = list(x["seeds_mse"])
    return C
C = build([x for x in R if canon(x)])
mean = lambda v: sum(v)/len(v)
spread = lambda v: 100*(max(v)-min(v))/mean(v)
def pairs(C):
    cells = defaultdict(list)
    for (m,d,h) in C: cells[(d,h)].append(m)
    for (d,h), ms in cells.items():
        for a,b in itertools.combinations(sorted(ms),2): yield (d,h,a,b)
def gap(A,B): ma,mb=mean(A),mean(B); return 100*abs(ma-mb)/max(ma,mb)
def decide(C, k=1.0, sfun=spread, keep=lambda p: True):
    n=dec=0
    for p in pairs(C):
        if not keep(p): continue
        d,h,a,b=p; A,B=C[(a,d,h)],C[(b,d,h)]
        n+=1; dec+= gap(A,B) > k*max(sfun(A),sfun(B))
    return n,dec
out={}
n,dcount=decide(C); out["base"]=(n,dcount,round(100*dcount/n,1))
# 1. threshold scale
for k in [0.5906, 1.5, 2.0, 3.0]:   # 1/1.693 = 0.5906 -> sigma estimate from range of 3 (d2)
    n,dd=decide(C,k=k); out[f"threshold x{k}"]=(n,dd,round(100*dd/n,1))
# 2. leave-one-seed-out: classification stability
flip=0; tot=0; stable_dec=0
for (d,h,a,b) in pairs(C):
    A,B=C[(a,d,h)],C[(b,d,h)]; full = gap(A,B)>max(spread(A),spread(B))
    res=[]
    for i in range(3):
        A2=[v for j,v in enumerate(A) if j!=i]; B2=[v for j,v in enumerate(B) if j!=i]
        res.append(gap(A2,B2)>max(spread(A2),spread(B2)))
    tot+=1; flip+= len(set(res+[full]))>1; stable_dec += all(res) and full
out["leave-one-seed-out: pairs whose verdict changes in any 2-seed subset"]=(flip,tot,round(100*flip/tot,1))
out["leave-one-seed-out: decidable under full and all three 2-seed subsets"]=(stable_dec,tot,round(100*stable_dec/tot,1))
# 3. exclude flagged and diverged cells
flag={("Crossformer","PEMS07",96)}
div=set()
for k,v in C.items():
    if k[0]=="Autoformer":
        md=st.median(v)
        if max(v)>1.0: div.add(k)
out["diverged Autoformer cells"]=sorted(div)
bad=flag|div
n,dd=decide(C,keep=lambda p: (p[2],p[0],p[1]) not in bad and (p[3],p[0],p[1]) not in bad)
out["excluding flagged batch-4 cell and 2 diverged cells"]=(n,dd,round(100*dd/n,1))
# 4. common coverage: models with all 24 cells
full=[m for m in set(k[0] for k in C) if sum(1 for k in C if k[0]==m)==24]
out["models with all 24 cells"]=sorted(full)
n,dd=decide(C,keep=lambda p: p[2] in full and p[3] in full); out["pairs among fully covered models"]=(n,dd,round(100*dd/n,1))
# complete blocks: both models have a complete model-dataset block
HOR={d:[12,24,48,96] for d in ["PEMS03","PEMS04","PEMS07","PEMS08"]}; HOR.update({d:[96,192,336,720] for d in ["ECL","Traffic"]})
comp=lambda m,d: all((m,d,h) in C for h in HOR[d])
n,dd=decide(C,keep=lambda p: comp(p[2],p[0]) and comp(p[3],p[0])); out["pairs inside complete model-dataset blocks"]=(n,dd,round(100*dd/n,1))
# per-model median spread on fully covered models' common cells (all 24 cells shared)
out["median spread, fully covered models (24 common cells each)"]={m:round(st.median(spread(C[k]) for k in C if k[0]==m),1) for m in sorted(full)}
# 5. rule vs Welch
if stats:
    ro=Counter(); wo=Counter(); agree=0; r_n=w_n=0
    for (d,h,a,b) in pairs(C):
        A,B=C[(a,d,h)],C[(b,d,h)]
        r= gap(A,B)>max(spread(A),spread(B))
        t=stats.ttest_ind(A,B,equal_var=False); w= (t.pvalue<0.05) if t.pvalue==t.pvalue else (mean(A)!=mean(B))
        r_n+=r; w_n+=w; agree+= r and w
        if r and not w: ro.update([a,b]); ro.update([f"h{h}"]) 
        if w and not r: wo.update([a,b])
    out["welch"]=dict(rule=r_n, welch=w_n, both=agree, rule_only_total=r_n-agree, welch_only_total=w_n-agree, rule_only_by_model_or_h=ro.most_common(), welch_only_by_model=wo.most_common())
# 6. self claim on wide (base + config 'canonical') set
wide=dict(C)
for x in R:
    if "config" in x and "canonical" in x["config"].lower() and "ablation" not in x:
        k=(x["model"],x["dataset"],x["pred_len"]); wide.setdefault(k,list(x["seeds_mse"]))
for var,bb in [("SECrossformer","Crossformer"),("MultiRel","iTransformer")]:
    for name,CC in [("base",C),("wide",wide)]:
        cells=[(d,h) for (m,d,h) in CC if m==var and (bb,d,h) in CC]
        lower_s=sum(spread(CC[(var,d,h)])<spread(CC[(bb,d,h)]) for d,h in cells)
        lower_m=sum(mean(CC[(var,d,h)])<mean(CC[(bb,d,h)]) for d,h in cells)
        out[f"self {bb}->{var} {name}"]=dict(cells=len(cells),variant_lower_spread=lower_s,variant_lower_mean=lower_m)
for k,v in out.items(): print(k, ":", v)
json.dump({k:(v if not isinstance(v,tuple) else list(v)) for k,v in out.items()}, open("rebuttal_checks.json","w"), indent=1, default=str)
