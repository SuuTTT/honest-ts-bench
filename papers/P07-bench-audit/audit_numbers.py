"""Independent number audit for P07 (ICASSP 2027, "How wrong is a copied baseline?").

Re-implements every definition from the paper text (Sec. 2, Eq. (1)) directly on the frozen
record code/P07-bench-audit/audit.json. Does NOT import make_tables_extra.py or
sensitivity_canonical.py.

Definitions used (from main.tex):
  cell c           = (model, dataset, pred_len); canonical cell = record with neither `config` nor `ablation`
  m_bar_c          = mean of the three per-seed MSEs (recomputed from seeds_mse, also compared to mean_mse)
  delta_c          = 100 * (m_bar_c - p_c) / p_c, p_c = published_reference.value (non-null) of any record
                     whose (model, dataset, pred_len) is a canonical cell
  s_c              = 100 * (max_k m_ck - min_k m_ck) / m_bar_c
  g^{AB}_c         = 100 * |m_bar^A - m_bar^B| / max(m_bar^A, m_bar^B)
  decidable        = g > max(s^A, s^B)   (strict, as in Eq. (1))
  disjoint seeds   = max(seeds of the better) < min(seeds of the worse)

usage:  python audit_numbers.py        writes audit_numbers.json next to this script
"""
import json, os, itertools, statistics as st
from collections import defaultdict, Counter

HERE = os.path.dirname(os.path.abspath(__file__))
REC = os.path.join(HERE, "..", "..", "code", "P07-bench-audit", "audit.json")
D = json.load(open(REC, encoding="utf-8"))
R = D["results"]
O = {}

PEMS = ["PEMS03", "PEMS04", "PEMS07", "PEMS08"]; LTSF = ["ECL", "Traffic"]; DS = PEMS + LTSF
HOR = {d: [12, 24, 48, 96] for d in PEMS}; HOR.update({d: [96, 192, 336, 720] for d in LTSF})
LIT = ["Autoformer", "Crossformer", "DLinear", "FEDformer", "Nonstationary_Transformer", "PatchTST",
       "TimeMixer", "TimesNet", "iTransformer"]
MASK = ["SECrossformer", "MultiRel", "StructMamba"]

def key(x): return (x["model"], x["dataset"], x["pred_len"])
def mean(v): return sum(v) / len(v)
def spread(v): return 100.0 * (max(v) - min(v)) / mean(v)
def med(v): return st.median(v)
def r1(x): return None if x is None else round(x, 4)

# ---------------------------------------------------------------- cell set
is_canon = lambda x: "config" not in x and "ablation" not in x
C = {}
for x in R:
    if is_canon(x):
        assert key(x) not in C, key(x)
        C[key(x)] = x
SEEDS = {k: list(x["seeds_mse"]) for k, x in C.items()}
assert all(len(s) == 3 and None not in s for s in SEEDS.values())
M = {k: mean(s) for k, s in SEEDS.items()}
S = {k: spread(s) for k, s in SEEDS.items()}
O["record"] = dict(total=len(R), canonical=len(C), tagged=len(R) - len(C),
                   with_config=sum("config" in x for x in R), with_ablation=sum("ablation" in x for x in R),
                   runs=sum(len(s) for s in SEEDS.values()),
                   models=sorted(set(k[0] for k in C)), n_models=len(set(k[0] for k in C)),
                   datasets=sorted(set(k[1] for k in C)), n_datasets=len(set(k[1] for k in C)),
                   max_abs_mean_mse_vs_recomputed=max(abs(C[k]["mean_mse"] - M[k]) for k in C),
                   all_provenance_metrics_npy_index1=all("metrics.npy[1]" in C[k]["provenance"] for k in C),
                   all_have_harvest_date=all(C[k].get("harvested") for k in C),
                   protocol_block=D["protocol"])

# ---------------------------------------------------------------- coverage (Table 1)
cov = {}
for m in LIT + MASK:
    cov[m] = {d: "".join("x" if (m, d, h) in C else "o" for h in HOR[d]) for d in DS}
    cov[m]["n"] = sum(1 for k in C if k[0] == m)
O["coverage"] = dict(per_model=cov, per_dataset={d: sum(1 for k in C if k[1] == d) for d in DS},
                     complete_blocks=sum(1 for m in LIT + MASK for d in DS if all((m, d, h) in C for h in HOR[d])),
                     blocks=len(LIT + MASK) * len(DS),
                     off_grid_cells=[k for k in C if k[2] not in HOR[k[1]] or k[0] not in LIT + MASK],
                     iTransformer_cells=sorted([k for k in C if k[0] == "iTransformer"]))
dates = sorted(C[k]["harvested"] for k in C)
gpu = Counter()
for k in C:
    b = C[k]["box"].upper()
    for g in ["3060", "3070", "5060", "P4000", "A4000", "A16"]:
        if g in b: gpu[g] += 1
O["harvest"] = dict(first=dates[0], last=dates[-1], gpu_type_mentions=dict(gpu), n_gpu_types=len(gpu),
                    boxes=dict(Counter(C[k]["box"] for k in C)),
                    all_records_dates=[min(str(x.get("harvested")) for x in R if x.get("harvested")),
                                       max(str(x.get("harvested")) for x in R if x.get("harvested"))])
O["hardware_status"] = {str(k): C[k]["status"] for k in C if "status" in C[k]}
O["canonical_notes_mentioning_batch_or_OOM"] = {str(k): C[k]["note"] for k in C if "note" in C[k]
                                                and any(w in C[k]["note"].lower() for w in ("batch", "oom", "memory"))}

# ---------------------------------------------------------------- matched cells (Tables 2, 3)
MATCH = []
for i, x in enumerate(R):
    pr = x.get("published_reference")
    if not pr or pr.get("value") in (None, 0): continue
    k = key(x)
    if k not in C: continue
    p = pr["value"]; d = 100 * (M[k] - p) / p
    MATCH.append(dict(idx=i, k=k, p=p, m=M[k], delta=d, s=S[k], source=pr["source"],
                      record_tagged=not is_canon(x), record_config=x.get("config"), record_mean=x["mean_mse"]))
assert len(set(r["k"] for r in MATCH)) == len(MATCH)
dl = [r["delta"] for r in MATCH]
def blk(sel):
    v = [r for r in MATCH if sel(r)]
    if not v: return None
    ds = [r["delta"] for r in v]
    return dict(n=len(v), median=r1(med(ds)), min=r1(min(ds)), max=r1(max(ds)),
                exceed_own_spread=sum(abs(r["delta"]) > r["s"] for r in v),
                rerun_better=sum(r["delta"] < 0 for r in v))
O["matched"] = dict(
    n=len(MATCH), all=blk(lambda r: True),
    by_model={m: blk(lambda r, m=m: r["k"][0] == m) for m in ["iTransformer", "TimesNet", "Crossformer"]},
    by_horizon={h: blk(lambda r, h=h: r["k"][2] == h) for h in [12, 24, 48, 96]},
    by_dataset={d: blk(lambda r, d=d: r["k"][1] == d) for d in PEMS},
    range_pp=r1(max(dl) - min(dl)),
    abs_gt10=sum(abs(v) > 10 for v in dl), abs_gt20=sum(abs(v) > 20 for v in dl),
    h12_max_abs=r1(max(abs(r["delta"]) for r in MATCH if r["k"][2] == 12)),
    h96_cells=[(r["k"], r1(r["delta"])) for r in MATCH if r["k"][2] == 96],
    models_by_dataset={d: sorted(set(r["k"][0] for r in MATCH if r["k"][1] == d)) for d in PEMS},
    sources_by_model={m: dict(Counter(r["source"] for r in MATCH if r["k"][0] == m))
                      for m in ["iTransformer", "TimesNet", "Crossformer"]},
    pref_from_tagged_record=[(r["k"], r["record_config"]) for r in MATCH if r["record_tagged"]],
    cells=[dict(k=r["k"], p=r["p"], m=r1(r["m"]), delta=r1(r["delta"]), s=r1(r["s"]), source=r["source"])
           for r in sorted(MATCH, key=lambda r: r["k"])])
# notes on the tagged records that carry iTransformer p_c
O["matched"]["tagged_pref_record_notes"] = {str(key(R[r["idx"]])): R[r["idx"]].get("note") for r in MATCH if r["record_tagged"]}
# published references that exist but did not match / are null
O["pref_null_on_canonical"] = sum(1 for x in R if "published_reference" in x and x["published_reference"].get("value") is None and key(x) in C)
O["pref_nonnull_not_matched"] = [(key(x), x["published_reference"]["value"], x["published_reference"]["source"][:50])
                                 for x in R if x.get("published_reference") and x["published_reference"].get("value") not in (None, 0) and key(x) not in C]

# ---------------------------------------------------------------- seed spread (Sec 4.2, Fig 2)
per_model = {}
for m in LIT + MASK:
    v = [S[k] for k in C if k[0] == m]
    wk = max((k for k in C if k[0] == m), key=lambda k: S[k])
    per_model[m] = dict(n=len(v), median=r1(med(v)), min=r1(min(v)), max=r1(max(v)), argmax=wk)
O["spread"] = dict(per_model=per_model, all_min=r1(min(S.values())), all_max=r1(max(S.values())),
                   all_median=r1(med(list(S.values()))),
                   argmin=min(S, key=S.get), argmax=max(S, key=S.get),
                   n_cells_below_0p05=sum(v < 0.05 for v in S.values()),
                   models_median_gt={t: sum(per_model[m]["median"] > t for m in per_model) for t in (2, 3, 5)})
O["spread"]["autoformer_P03_96_seeds"] = SEEDS[("Autoformer", "PEMS03", 96)]
div = {}
for k in C:
    s = SEEDS[k]
    for j, v in enumerate(s):
        sib = [s[i] for i in range(3) if i != j]
        if v > 1.0:
            div.setdefault(str(k), []).append(dict(seed=v, siblings=sib, ratio_to_sib_median=r1(v / med(sib)),
                                                   ratio_to_cell_median=r1(v / med(s)), spread=r1(S[k])))
O["spread"]["cells_with_seed_gt_1"] = div
O["spread"]["records_any_with_seed_gt_1"] = [(key(x), x.get("config"), x.get("ablation")) for x in R
                                              if any(v is not None and v > 1.0 for v in x["seeds_mse"])]
dk = [k for k in C if any(v > 1.0 for v in SEEDS[k])]
af = [S[k] for k in C if k[0] == "Autoformer" and k not in dk]
O["spread"]["autoformer_without_diverged"] = dict(n=len(af), median=r1(med(af)), max=r1(max(af)))
O["spread"]["autoformer_h96"] = {str(k): r1(S[k]) for k in C if k[0] == "Autoformer" and k[2] == 96}
O["spread"]["widest_cell_by_model_dataset"] = {m: {d: r1(max([S[k] for k in C if k[0] == m and k[1] == d], default=float('nan'))) for d in DS}
                                               for m in ["Autoformer", "TimesNet", "FEDformer"]}

# ---------------------------------------------------------------- decidability (Table 4)
bycell = defaultdict(list)
for k in C: bycell[(k[1], k[2])].append(k[0])
P = []
for (d, h), ms in bycell.items():
    for a, b in itertools.combinations(sorted(ms), 2):
        ka, kb = (a, d, h), (b, d, h)
        g = 100 * abs(M[ka] - M[kb]) / max(M[ka], M[kb]); w = max(S[ka], S[kb])
        bt, wt = (ka, kb) if M[ka] < M[kb] else (kb, ka)
        P.append(dict(d=d, h=h, a=a, b=b, g=g, w=w, dec=g > w, disj=max(SEEDS[bt]) < min(SEEDS[wt])))
def dshare(sel):
    q = [p for p in P if sel(p)]; n = len(q); k = sum(p["dec"] for p in q); j = sum(p["disj"] for p in q)
    return dict(pairs=n, dec=k, dec_pct=round(100 * k / n, 1), disj=j, disj_pct=round(100 * j / n, 1))
und = [p for p in P if not p["dec"]]
top = max(und, key=lambda p: p["g"])
O["decide"] = dict(
    all=dshare(lambda p: True), by_dataset={d: dshare(lambda p, d=d: p["d"] == d) for d in DS},
    by_horizon_pems={h: dshare(lambda p, h=h: p["d"] in PEMS and p["h"] == h) for h in HOR["PEMS03"]},
    by_horizon_ltsf={h: dshare(lambda p, h=h: p["d"] in LTSF and p["h"] == h) for h in HOR["ECL"]},
    by_model={m: dshare(lambda p, m=m: m in (p["a"], p["b"])) for m in LIT + MASK},
    ties_equal=sum(p["g"] == p["w"] for p in P),
    undecidable=len(und), und_gap_median=r1(med([p["g"] for p in und])),
    und_gap_gt20=sum(p["g"] > 20 for p in und), und_gap_ge20=sum(p["g"] >= 20 for p in und),
    und_max=dict(gap=r1(top["g"]), spread=r1(top["w"]), d=top["d"], h=top["h"], a=top["a"], b=top["b"]),
    autoformer_pairs=dshare(lambda p: "Autoformer" in (p["a"], p["b"])),
    autoformer_P03_96_pairs=dshare(lambda p: "Autoformer" in (p["a"], p["b"]) and p["d"] == "PEMS03" and p["h"] == 96))

# ---------------------------------------------------------------- ECL/Traffic leaderboard (Table 6)
rows = [m for m in LIT + MASK if any((m, d, h) in C for d in LTSF for h in HOR[d])]
tab = {}; nonbest = 0; dag = []
for d in LTSF:
    for h in HOR[d]:
        pres = [m for m in rows if (m, d, h) in C]
        best = min(pres, key=lambda m: M[(m, d, h)])
        for m in pres:
            k = (m, d, h); cell = dict(mean=round(M[k], 3), mean4=round(M[k], 4), s=round(S[k], 1), s_raw=r1(S[k]), bold=m == best)
            if m != best:
                nonbest += 1
                g = 100 * (M[k] - M[(best, d, h)]) / max(M[k], M[(best, d, h)])
                w = max(S[k], S[(best, d, h)])
                cell.update(gap=r1(g), wider=r1(w), dagger=g < w)
                if g < w: dag.append(dict(cell=k, best=best, gap=r1(g), s=r1(S[k]), s_best=r1(S[(best, d, h)])))
            tab["%s|%s-%d" % (m, d, h)] = cell
ltsfS = {m: [S[(m, d, h)] for d in LTSF for h in HOR[d] if (m, d, h) in C] for m in rows}
widest = sorted(((S[k], k) for k in C if k[1] in LTSF), reverse=True)[:6]
O["ltsf"] = dict(cells=tab, n_entries=len(tab), nonbest=nonbest, daggers=dag, n_daggers=len(dag),
                 max_s={m: r1(max(v)) for m, v in ltsfS.items()}, min_s={m: r1(min(v)) for m, v in ltsfS.items()},
                 widest=[(r1(s), k) for s, k in widest],
                 timesnet_ecl336_gap=r1(100 * (M[("TimesNet", "ECL", 336)] - M[("Crossformer", "ECL", 336)]) / M[("TimesNet", "ECL", 336)]))

# ---------------------------------------------------------------- self-claim (Table 5, Sec 4.4)
def pair(back, var):
    ks = sorted({(k[1], k[2]) for k in C if k[0] == back} & {(k[1], k[2]) for k in C if k[0] == var})
    out = []
    for d, h in ks:
        kb, kv = (back, d, h), (var, d, h)
        out.append(dict(cell=(d, h), s_back=r1(S[kb]), s_var=r1(S[kv]), m_back=r1(M[kb]), m_var=r1(M[kv])))
    return dict(cells=out, n=len(out), var_better_s=sum(o["s_var"] < o["s_back"] for o in out),
                var_better_m=sum(o["m_var"] < o["m_back"] for o in out),
                back_worst_all=r1(max(S[k] for k in C if k[0] == back)), var_worst_all=r1(max(S[k] for k in C if k[0] == var)),
                back_worst_matched=r1(max(o["s_back"] for o in out)), var_worst_matched=r1(max(o["s_var"] for o in out)),
                back_median_m=r1(med([M[(back,) + c["cell"]] for c in out])),
                var_median_m=r1(med([M[(var,) + c["cell"]] for c in out])))
O["self"] = {"Crossformer->SECrossformer": pair("Crossformer", "SECrossformer"),
             "iTransformer->MultiRel": pair("iTransformer", "MultiRel")}

# ---------------------------------------------------------------- sensitivity (Sec 3, last paragraph)
WX = [x for x in R if not is_canon(x) and "canonical" in str(x.get("config", "")).lower()]
WX_noabl = [x for x in WX if "ablation" not in x]
W = dict(C)
coll = []
for x in WX:
    if key(x) in W: coll.append(key(x))
    W[key(x)] = x
WS = {k: list(x["seeds_mse"]) for k, x in W.items()}
WM = {k: mean(v) for k, v in WS.items()}; WSp = {k: spread(v) for k, v in WS.items()}
wm = []
for x in R:
    pr = x.get("published_reference")
    if pr and pr.get("value") not in (None, 0) and key(x) in W:
        wm.append(100 * (WM[key(x)] - pr["value"]) / pr["value"])
wb = defaultdict(list)
for k in W: wb[(k[1], k[2])].append(k[0])
wp = []
for (d, h), ms in wb.items():
    for a, b in itertools.combinations(sorted(ms), 2):
        ka, kb = (a, d, h), (b, d, h)
        wp.append(100 * abs(WM[ka] - WM[kb]) / max(WM[ka], WM[kb]) > max(WSp[ka], WSp[kb]))
lead = {}
for d in LTSF:
    for h in HOR[d]:
        b0 = min([m for m in rows if (m, d, h) in C], key=lambda m: M[(m, d, h)])
        b1 = min([k[0] for k in W if k[1] == d and k[2] == h], key=lambda m: WM[(m, d, h)])
        lead["%s-%d" % (d, h)] = (b0, b1)
O["sensitivity"] = dict(n_canonical_config=len(WX), n_with_ablation_too=len(WX) - len(WX_noabl), collisions=coll,
                        cells=len(W), matched=len(wm), delta_min=r1(min(wm)), delta_max=r1(max(wm)), delta_median=r1(med(wm)),
                        pairs=len(wp), dec_pct=round(100 * sum(wp) / len(wp), 1),
                        leaders=lead, leaders_changed=sum(a != b for a, b in lead.values()),
                        configs=dict(Counter(x["config"] for x in WX)))

json.dump(O, open(os.path.join(HERE, "audit_numbers.json"), "w", encoding="utf-8"), indent=1, default=str)
print("wrote audit_numbers.json")
