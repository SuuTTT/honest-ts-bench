"""Reviewer-response numbers for the ICASSP paper (2026-09-20).

Two questions, both answered from the frozen audit record:

(1) SENSITIVITY TO THE 'CANONICAL' DEFINITION.  The paper's cell set is the one
    used by the original figure script: a record is canonical when it carries
    neither a `config` nor an `ablation` key (205 cells).  324 records are
    excluded.  Of those, exactly 81 carry a `config` string that itself reads
    "canonical" (case-insensitive) -- e.g. "PHASE-3 canonical (d256/e3)",
    "canonical d256 lr5e-4 (MultiRel protocol)", "CANONICAL (d256/e3)".  Those
    81 records land on 81 model-dataset-horizon keys, none of which collides
    with a canonical cell, and each carries three seeds.  This script recomputes
    every headline number of the paper under BASE (205 cells) and under
    WIDE (205 + 81 = 286 cells) and prints them side by side.

(2) AUTOFORMER'S DIVERGED SEEDS.  Divergence rule, fixed from the data:
    a seed has DIVERGED when its test MSE exceeds 1.0 -- i.e. it is worse than
    the trivial predict-the-training-mean forecast on z-normalised data -- AND
    it is at least 1.5x the median of its own cell's three seeds.  Over all 205
    canonical cells exactly two satisfy it, both Autoformer at horizon 96
    (PEMS03: 0.479/0.592/1.424 and PEMS07: 1.499/0.799/0.771).  The script
    reports Autoformer's median and maximum spread with those two cells dropped.

It also confirms which accuracy metrics the record stores.

usage:  python sensitivity_canonical.py [path-to-audit.json]
writes: sensitivity_canonical.txt  (next to this script)
"""
import json, os, sys, collections, itertools, statistics as st

AUDIT = sys.argv[1] if len(sys.argv) > 1 else \
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "code", "P07-bench-audit", "audit.json")
OUT = os.path.dirname(os.path.abspath(__file__))
DOC = json.load(open(AUDIT, encoding="utf-8"))
ALL = DOC["results"]

# Transcription errors in the record's published values, verified against the source tables
# (verify_published.py); the frozen record is left unchanged and the corrections are applied here.
_CORR = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "code",
                                    "P07-bench-audit", "published_corrections.json")))["corrections"]
CORR = {(c["model"], c["dataset"], c["pred_len"]): c["published_value"] for c in _CORR}

N = open(os.path.join(OUT, "sensitivity_canonical.txt"), "w", encoding="utf-8")
def note(*a):
    s = " ".join(str(v) for v in a)
    print(s); N.write(s + "\n")

PEMS = ["PEMS03", "PEMS04", "PEMS07", "PEMS08"]; LTSF = ["ECL", "Traffic"]
H = {d: [12, 24, 48, 96] for d in PEMS}; H.update({d: [96, 192, 336, 720] for d in LTSF})

def spr(s):
    mu = sum(s) / len(s)
    return 100 * (max(s) - min(s)) / mu

def is_base(x):
    return "config" not in x and "ablation" not in x

def is_widen(x):
    """An excluded record whose own config string calls itself canonical."""
    return (not is_base(x)) and "canonical" in str(x.get("config", "")).lower()

# ---------------------------------------------------------------- metrics ----
keys = collections.Counter()
for x in ALL:
    keys.update(x.keys())
note("=== metrics stored in the record ===")
note("record keys:", dict(keys))
note("accuracy fields:", sorted(k for k in keys if "mse" in k or "mae" in k or "rmse" in k
                                or "mape" in k or "metric" in k))
note("any MAE/RMSE/MAPE/SMAPE anywhere in the file:",
     any(t in open(AUDIT, encoding="utf-8").read().lower()
         for t in ("mae", "rmse", "mape", "smape")))
note("")

# ------------------------------------------------------------- cell sets -----
def build(sel):
    canon, seeds, rec = {}, {}, {}
    for x in ALL:
        if not sel(x):
            continue
        k = (x["model"], x["dataset"], x["pred_len"])
        canon[k] = x["mean_mse"]; rec[k] = x
        s = [v for v in x["seeds_mse"] if v is not None]
        if len(s) >= 2:
            seeds[k] = s
    return canon, seeds, rec

BASE = build(is_base)
WIDE = build(lambda x: is_base(x) or is_widen(x))

W = [x for x in ALL if is_widen(x)]
note("=== the widened records ===")
note("records total", len(ALL), "| base canonical", len(BASE[0]),
     "| excluded", len(ALL) - len(BASE[0]),
     "| of the excluded, config says 'canonical':", len(W))
note("their config strings:", dict(collections.Counter(x["config"] for x in W)))
note("their models:", dict(collections.Counter(x["model"] for x in W)))
note("their datasets:", dict(collections.Counter(x["dataset"] for x in W)))
note("distinct (model,dataset,horizon) keys:",
     len(set((x["model"], x["dataset"], x["pred_len"]) for x in W)),
     "| colliding with a base canonical cell:",
     sum(1 for x in W if (x["model"], x["dataset"], x["pred_len"]) in BASE[0]),
     "| all three-seed:", all(len([v for v in x["seeds_mse"] if v is not None]) == 3 for x in W))
note("")

# ---------------------------------------------------------- headline numbers --
def headline(tag, pack):
    canon, seeds, rec = pack
    note("---------------- %s ----------------" % tag)
    note("cells: %d | per-seed runs: %d | models: %d"
         % (len(canon), sum(len(s) for s in seeds.values()),
            len(set(k[0] for k in canon))))
    note("models:", sorted(set(k[0] for k in canon)))
    note("cells per dataset:", {d: sum(1 for k in canon if k[1] == d) for d in PEMS + LTSF})

    # ---- matched cells / discrepancy -------------------------------------
    best = {}
    for x in ALL:
        pr = x.get("published_reference")
        if not pr:
            continue
        k = (x["model"], x["dataset"], x["pred_len"])
        c = canon.get(k)
        p = pr.get("value") if isinstance(pr, dict) else pr
        p = CORR.get((x["model"], x["dataset"], x["pred_len"]), p)
        if c is None or p in (None, 0):
            continue
        best.setdefault(k, (k, c, p, 100 * (c - p) / p))
    rows = list(best.values())
    v = [t[3] for t in rows]
    note("matched cells (a published number for the same model/dataset/horizon): %d" % len(rows))
    note("discrepancy (our rerun - published)/published, %%:  median %+.1f  min %+.1f  max %+.1f"
         % (st.median(v), min(v), max(v)))
    note("our rerun the better number in %d/%d cells" % (sum(1 for t in rows if t[3] < 0), len(rows)))
    for tol in (5, 10, 20, 50):
        w = sum(1 for t in rows if abs(t[3]) <= tol)
        note("  within +/-%2d%%: %d/%d = %.0f%%" % (tol, w, len(rows), 100 * w / len(rows)))
    ex = sum(1 for t in rows if t[0] in seeds and abs(t[3]) > spr(seeds[t[0]]))
    note("  discrepancy exceeds the cell's own seed spread in %d/%d cells" % (ex, len(rows)))

    # ---- seed spread ------------------------------------------------------
    sp = {k: spr(s) for k, s in seeds.items()}
    note("seed spread over cells: min %.1f%%  median %.1f%%  max %.1f%%"
         % (min(sp.values()), st.median(list(sp.values())), max(sp.values())))
    permodel = collections.defaultdict(list)
    for k, s in sp.items():
        permodel[k[0]].append(s)
    note("per-model median spread:",
         {m: round(st.median(x), 1) for m, x in sorted(permodel.items(),
                                                       key=lambda t: st.median(t[1]))})

    # ---- decidability -----------------------------------------------------
    cells = collections.defaultdict(list)
    for (m, d, h) in seeds:
        cells[(d, h)].append(m)
    pairs = []
    for (d, h), ms in cells.items():
        for a, b in itertools.combinations(sorted(ms), 2):
            sa, sb = seeds[(a, d, h)], seeds[(b, d, h)]
            ma, mb = sum(sa) / len(sa), sum(sb) / len(sb)
            gap = 100 * abs(ma - mb) / max(ma, mb)
            widest = max(spr(sa), spr(sb))
            better, worse = (sa, sb) if ma < mb else (sb, sa)
            pairs.append(dict(d=d, gap=gap, spread=widest, dec=gap > widest,
                              disj=max(better) < min(worse)))
    n = len(pairs); k = sum(p["dec"] for p in pairs); j = sum(p["disj"] for p in pairs)
    note("pairwise comparisons: %d | decidable (gap > wider spread) %d = %.0f%% | undecidable %d | disjoint seeds %d = %.0f%%"
         % (n, k, 100 * k / n, n - k, j, 100 * j / n))
    for d in PEMS + LTSF:
        P = [p for p in pairs if p["d"] == d]
        note("  %s: %d pairs, %.0f%% decidable, %.0f%% undecidable"
             % (d, len(P), 100 * sum(p["dec"] for p in P) / len(P),
                100 * (1 - sum(p["dec"] for p in P) / len(P))))

    # ---- ECL / Traffic leaderboard ---------------------------------------
    note("ECL/Traffic leaderboard (best mean MSE per column):")
    lead = {}
    tie = tot = 0
    for d in LTSF:
        for h in H[d]:
            present = [m for m in set(k[0] for k in canon) if (m, d, h) in canon]
            if not present:
                continue
            bm = min(present, key=lambda m: canon[(m, d, h)])
            lead[(d, h)] = bm
            note("  %-8s h%-4d best %-28s %.4f  (spread %.1f%%)  among %d models"
                 % (d, h, bm, canon[(bm, d, h)], spr(seeds[(bm, d, h)]), len(present)))
            for m in present:
                if m == bm:
                    continue
                tot += 1
                gap = 100 * (canon[(m, d, h)] - canon[(bm, d, h)]) / canon[(m, d, h)]
                if gap <= max(spr(seeds[(m, d, h)]), spr(seeds[(bm, d, h)])):
                    tie += 1
    note("  non-best entries %d | undecidable against the column best %d" % (tot, tie))
    note("")
    return dict(cells=len(canon), runs=sum(len(s) for s in seeds.values()),
                matched=len(rows), med=st.median(v), lo=min(v), hi=max(v),
                w10=sum(1 for t in rows if abs(t[3]) <= 10), w20=sum(1 for t in rows if abs(t[3]) <= 20),
                pairs=n, dec=k, decpc=100 * k / n, lead=lead,
                sprmin=min(sp.values()), sprmax=max(sp.values()))

note("=== TASK 1: sensitivity to the 'canonical' definition ===")
b = headline("BASE  (paper: 205 cells, config/ablation-free records only)", BASE)
w = headline("WIDE  (base + the 81 self-described-canonical records)", WIDE)

note("---------------- BASE vs WIDE, side by side ----------------")
note("cells                       %6d   %6d" % (b["cells"], w["cells"]))
note("per-seed runs               %6d   %6d" % (b["runs"], w["runs"]))
note("matched cells               %6d   %6d" % (b["matched"], w["matched"]))
note("discrepancy median        %+8.1f %+8.1f" % (b["med"], w["med"]))
note("discrepancy min           %+8.1f %+8.1f" % (b["lo"], w["lo"]))
note("discrepancy max           %+8.1f %+8.1f" % (b["hi"], w["hi"]))
note("matched within +/-10%%      %4d/%-3d %4d/%-3d  (%.0f%% -> %.0f%%)"
     % (b["w10"], b["matched"], w["w10"], w["matched"],
        100 * b["w10"] / b["matched"], 100 * w["w10"] / w["matched"]))
note("matched within +/-20%%      %4d/%-3d %4d/%-3d  (%.0f%% -> %.0f%%)"
     % (b["w20"], b["matched"], w["w20"], w["matched"],
        100 * b["w20"] / b["matched"], 100 * w["w20"] / w["matched"]))
note("pairwise comparisons        %6d   %6d" % (b["pairs"], w["pairs"]))
note("decidable                   %6d   %6d" % (b["dec"], w["dec"]))
note("decidable share            %6.1f%%  %6.1f%%" % (b["decpc"], w["decpc"]))
note("seed spread min / max     %.1f%% / %.1f%%   %.1f%% / %.1f%%"
     % (b["sprmin"], b["sprmax"], w["sprmin"], w["sprmax"]))
ch = [k for k in b["lead"] if b["lead"][k] != w["lead"].get(k)]
note("ECL/Traffic column leaders that change: %d of %d" % (len(ch), len(b["lead"])))
cfg = {(x["model"], x["dataset"], x["pred_len"]): x.get("config") for x in W}
for k in sorted(ch):
    d, h = k
    ob, nb = b["lead"][k], w["lead"][k]
    note("  %-8s h%-4d %-14s %.4f  ->  %-14s %.4f   (new leader gains %.1f%%; its config: %s)"
         % (d, h, ob, BASE[0][(ob, d, h)], nb, WIDE[0][(nb, d, h)],
            100 * (BASE[0][(ob, d, h)] - WIDE[0][(nb, d, h)]) / BASE[0][(ob, d, h)],
            cfg.get((nb, d, h), "(base canonical)")))
note("new leaders by model:", dict(collections.Counter(w["lead"][k] for k in ch)))
note("")

# ------------------------------------------- TASK 2: Autoformer divergence ---
note("=== TASK 2: Autoformer's diverged seeds ===")
note("rule: a seed has DIVERGED when its MSE > 1.0 (worse than predicting the")
note("      training mean on z-normalised data) AND it is >= 1.5x the median of")
note("      its own cell's seeds.")
canon, seeds, rec = BASE
div = []
for k, s in seeds.items():
    med = st.median(s)
    if max(s) > 1.0 and max(s) >= 1.5 * med:
        div.append(k)
note("cells satisfying the rule over all %d canonical cells: %d" % (len(seeds), len(div)))
for k in sorted(div):
    note("   ", k, ["%.3f" % v for v in seeds[k]], "spread %.1f%%" % spr(seeds[k]))
af = {k: spr(s) for k, s in seeds.items() if k[0] == "Autoformer"}
note("Autoformer cells: %d | median spread %.1f%% | max spread %.1f%%"
     % (len(af), st.median(list(af.values())), max(af.values())))
afx = {k: v for k, v in af.items() if k not in div}
note("Autoformer with the %d diverged cells dropped: %d cells | median spread %.1f%% | max spread %.1f%%"
     % (len(div), len(afx), st.median(list(afx.values())), max(afx.values())))
note("   (the surviving maximum is %s)" % str(max(afx, key=afx.get)))
# alternative reading: drop only the diverged seed, keep the cell
alt = {}
for k in af:
    s = seeds[k]
    if k in div:
        s = [v for v in s if not (v > 1.0 and v >= 1.5 * st.median(seeds[k]))]
    alt[k] = spr(s)
note("alternative (drop only the diverged seed, keep the cell): median %.1f%% | max %.1f%%"
     % (st.median(list(alt.values())), max(alt.values())))
allspr = {k: spr(s) for k, s in seeds.items()}
allx = {k: v for k, v in allspr.items() if k not in div}
note("whole audit: spread range %.1f%%-%.1f%% | with the diverged cells dropped %.1f%%-%.1f%%"
     % (min(allspr.values()), max(allspr.values()), min(allx.values()), max(allx.values())))
N.close()
