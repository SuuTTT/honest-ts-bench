"""Regenerates the tables added on 2026-09-16 (coverage, discrepancy-by-horizon, decidability,
ECL/Traffic leaderboard) from honest-ts-bench/results/audit.json, using exactly the cell selection of
the paper's original figure script (mkfig7.py): a cell is 'canonical' when its record carries neither a
`config` nor an `ablation` key; seed spread is 100*(max-min)/mean over the three seeds; a matched cell is
any record with a `published_reference` whose (model, dataset, horizon) has a canonical entry.

usage:  python make_tables_extra.py [<path-to-audit.json> | <path-to-honest-ts-bench>]
writes: tab_coverage.tex  tab_disc.tex  tab_decide.tex  tab_ltsf.tex  numbers_extra.txt  (next to this script)

The default record is code/P07-bench-audit/audit.json in this repository.
"""
import json, sys, os, collections, itertools, statistics as st

B = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "code", "P07-bench-audit", "audit.json")
if len(sys.argv) == 1 and not os.path.exists(B):  # fall back to the copy kept with this repo's experiment code
    B = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "code", "P07-bench-audit", "audit.json")
AUDIT = B if os.path.isfile(B) else (
    os.path.join(B, "results", "audit.json") if os.path.isfile(os.path.join(B, "results", "audit.json"))
    else os.path.join(B, "audit.json"))
OUT = os.path.dirname(os.path.abspath(__file__))

# Transcription errors in the record's published values, verified against the source tables
# (verify_published.py); the frozen record is left unchanged and the corrections are applied here.
_CORR = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "code",
                                    "P07-bench-audit", "published_corrections.json")))["corrections"]
CORR = {(c["model"], c["dataset"], c["pred_len"]): c["published_value"] for c in _CORR}
ALL = json.load(open(AUDIT, encoding="utf-8"))["results"]

canon, seeds, rec = {}, {}, {}
for x in ALL:
    if "config" in x or "ablation" in x:
        continue
    k = (x["model"], x["dataset"], x["pred_len"])
    canon[k] = x["mean_mse"]; rec[k] = x
    s = [v for v in x["seeds_mse"] if v is not None]
    if len(s) >= 2:
        seeds[k] = s
assert len(canon) == 205 and sum(len(s) for s in seeds.values()) == 615, (len(canon), sum(len(s) for s in seeds.values()))

def spr(s):
    mu = sum(s) / len(s); return 100 * (max(s) - min(s)) / mu

NAME = {"Nonstationary_Transformer": "Nonstat.\\ Transf."}
# The three masked variants keep their repository names (SECrossformer, MultiRel, StructMamba), as in Fig. 3.
PEMS = ["PEMS03", "PEMS04", "PEMS07", "PEMS08"]; LTSF = ["ECL", "Traffic"]
H = {d: [12, 24, 48, 96] for d in PEMS}; H.update({d: [96, 192, 336, 720] for d in LTSF})
LIT = ["Autoformer", "Crossformer", "DLinear", "FEDformer", "Nonstationary_Transformer", "PatchTST", "TimeMixer", "TimesNet", "iTransformer"]
MASK = ["SECrossformer", "MultiRel", "StructMamba"]
MODELS = LIT + MASK
CITE = {"Autoformer": "wu2021autoformer", "Crossformer": "zhang2023crossformer", "DLinear": "zeng2023dlinear",
        "FEDformer": "zhou2022fedformer", "Nonstationary_Transformer": "liu2022nonstationary", "PatchTST": "nie2023patchtst",
        "TimeMixer": "wang2024timemixer", "TimesNet": "wu2023timesnet", "iTransformer": "liu2024itransformer"}
def label(m):  # row label as printed: published architectures carry their citation, our masked variants say so
    n = NAME.get(m, m); n += "\\" if n.endswith(".") else ""  # "Transf.\ " : inter-word space after an abbreviation
    return n + (" \\cite{%s}" % CITE[m] if m in CITE else " (ours)")
assert set(MODELS) == set(k[0] for k in canon)
N = open(os.path.join(OUT, "numbers_extra.txt"), "w", encoding="utf-8")
def note(*a):
    s = " ".join(str(v) for v in a); print(s); N.write(s + "\n")

# ---------------- Table: coverage ----------------
# Coverage marks and cell counts are descriptive: no direction arrows, no bold.
L = ["\\setlength{\\tabcolsep}{0.9pt}", "\\begin{tabular}{@{}l" + "c" * 6 + "r@{}}", "\\hline",
     "& \\multicolumn{4}{c}{PEMS} & & & \\\\",
     "model & " + " & ".join([d[-2:] for d in PEMS] + LTSF) + " & $n$\\\\", "\\hline"]
for i, m in enumerate(MODELS):
    if i == len(LIT): L.append("\\hline")
    marks = []
    for d in PEMS + LTSF:
        marks.append("{\\small$" + "".join("\\bullet" if (m, d, h) in canon else "\\circ" for h in H[d]) + "$}")
    L.append("%s & %s & %d\\\\" % (label(m), " & ".join(marks), sum(1 for k in canon if k[0] == m)))
L += ["\\hline", "$n$ & " + " & ".join(str(sum(1 for k in canon if k[1] == d)) for d in PEMS + LTSF) + " & %d\\\\" % len(canon), "\\hline", "\\end{tabular}"]
open(os.path.join(OUT, "tab_coverage.tex"), "w", encoding="utf-8").write("\n".join(L) + "\n")
full = sum(1 for m in MODELS for d in PEMS + LTSF if all((m, d, h) in canon for h in H[d]))
note("coverage: cells per dataset", {d: sum(1 for k in canon if k[1] == d) for d in PEMS + LTSF},
     "| fully covered model x dataset blocks", full, "of", len(MODELS) * 6,
     "| models with all 24 cells:", [m for m in MODELS if sum(1 for k in canon if k[0] == m) == 24])
gpus = set()
for x in rec.values():
    b = x["box"].upper()
    for g in ("3060", "3070", "5060", "A4000", "A16", "P4000"):
        if g in b: gpus.add(g)
note("GPU types named in canonical 'box' strings:", sorted(gpus), "| distinct box strings:", len(set(x["box"] for x in rec.values())),
     "| harvest dates:", min(str(x.get("harvested")) for x in rec.values() if x.get("harvested")), "to", max(str(x.get("harvested")) for x in rec.values() if x.get("harvested")))
note("records total", len(ALL), "| canonical", len(canon), "| tagged (config or ablation), excluded", len(ALL) - len(canon),
     "| with config", sum(1 for x in ALL if "config" in x), "| with ablation", sum(1 for x in ALL if "ablation" in x))
note("status notes on canonical cells:", [(k, x["status"][:70]) for k, x in rec.items() if "status" in x])

# ---------------- matched cells (32) ----------------
rows = []
for x in ALL:
    pr = x.get("published_reference")
    if not pr: continue
    k = (x["model"], x["dataset"], x["pred_len"]); c = canon.get(k)
    p = pr.get("value") if isinstance(pr, dict) else pr
    p = CORR.get((x["model"], x["dataset"], x["pred_len"]), p)
    if c is None or p in (None, 0): continue
    rows.append((k, c, p, 100 * (c - p) / p))
assert len(rows) == 32
def block(sel, label):
    v = [t[3] for t in rows if sel(t)]
    ex = sum(1 for t in rows if sel(t) and abs(t[3]) > spr(seeds[t[0]]))
    return "%s & %d & $%+.0f$ & $%+.0f$ & $%+.0f$ & %d\\\\" % (label, len(v), st.median(v), min(v), max(v), ex), (len(v), st.median(v), min(v), max(v), ex)
L = ["\\begin{tabular}{@{}lrrrrr@{}}", "\\hline", "subset & cells & median $\\delta$ & min $\\delta$ & max $\\delta$ & $|\\delta|>s$\\\\", "\\hline"]
for h in [12, 24, 48, 96]:
    s, t = block(lambda r, h=h: r[0][2] == h, "horizon %d" % h); L.append(s); note("disc by horizon", h, t)
L.append("\\hline")
for d in PEMS:
    s, t = block(lambda r, d=d: r[0][1] == d, d); L.append(s); note("disc by dataset", d, t)
L.append("\\hline")
s, t = block(lambda r: True, "all"); L.append(s); note("disc all", t)
L += ["\\hline", "\\end{tabular}"]
open(os.path.join(OUT, "tab_disc.tex"), "w", encoding="utf-8").write("\n".join(L) + "\n")
note("|disc|>10/20/50%:", [sum(1 for t in rows if abs(t[3]) > q) for q in (10, 20, 50)],
     "| h96 cells with |disc|>60%:", sum(1 for t in rows if t[0][2] == 96 and abs(t[3]) > 60), "of", sum(1 for t in rows if t[0][2] == 96),
     "| h12 max |disc|:", max(abs(t[3]) for t in rows if t[0][2] == 12))
note("models per dataset in matched set:", {d: sorted(set(t[0][0] for t in rows if t[0][1] == d)) for d in PEMS})

# ---------------- decidability ----------------
cells = collections.defaultdict(list)
for (m, d, h) in seeds: cells[(d, h)].append(m)
pairs = []
for (d, h), ms in cells.items():
    for a, b in itertools.combinations(sorted(ms), 2):
        sa, sb = seeds[(a, d, h)], seeds[(b, d, h)]; ma, mb = sum(sa) / len(sa), sum(sb) / len(sb)
        gap = 100 * abs(ma - mb) / max(ma, mb)              # improvement the better model would claim over the worse
        widest = max(spr(sa), spr(sb))
        better, worse = (sa, sb) if ma < mb else (sb, sa)
        pairs.append(dict(d=d, h=h, a=a, b=b, gap=gap, spread=widest, dec=gap > widest, disj=max(better) < min(worse)))
def agg(sel):
    P = [p for p in pairs if sel(p)]; n = len(P); k = sum(p["dec"] for p in P); j = sum(p["disj"] for p in P)
    return n, k, j
# Decidable share: higher settles more comparisons (arrow); datasets are not competitors (no bold).
L = ["\\begin{tabular}{@{}lrrrrr@{}}", "\\hline", "dataset & pairs & \\multicolumn{2}{c}{gap $>$ spread $s$ $\\uparrow$} & \\multicolumn{2}{c@{}}{disjoint seeds $\\uparrow$}\\\\", "\\hline"]
for d in PEMS + LTSF:
    n, k, j = agg(lambda p, d=d: p["d"] == d); L.append("%s & %d & %d & %d\\%% & %d & %d\\%%\\\\" % (d, n, k, round(100 * k / n), j, round(100 * j / n))); note("decide", d, n, k, j)
L.append("\\hline"); n, k, j = agg(lambda p: True); L.append("all & %d & %d & %d\\%% & %d & %d\\%%\\\\" % (n, k, round(100 * k / n), j, round(100 * j / n)))
L += ["\\hline", "\\end{tabular}"]
open(os.path.join(OUT, "tab_decide.tex"), "w", encoding="utf-8").write("\n".join(L) + "\n")
note("decide all", n, k, j, "| undecidable", n - k, "| %.0f%% decidable" % (100 * k / n))
for grp, hs in (("PEMS", [12, 24, 48, 96]), ("LTSF", [96, 192, 336, 720])):
    for h in hs:
        n_, k_, j_ = agg(lambda p, h=h, grp=grp: p["h"] == h and ((p["d"] in LTSF) == (grp == "LTSF"))); note("decide by horizon", grp, h, n_, k_, "%.0f%%" % (100 * k_ / n_), j_)
for m in MODELS:
    n_, k_, j_ = agg(lambda p, m=m: m in (p["a"], p["b"])); note("decide by model", m, n_, k_, "%.0f%%" % (100 * k_ / n_))
gaps = [p["gap"] for p in pairs]
note("gap median %.1f%% | pairs with gap<5%%: %d, <10%%: %d, <20%%: %d" % (st.median(gaps), sum(g < 5 for g in gaps), sum(g < 10 for g in gaps), sum(g < 20 for g in gaps)))
und = [p for p in pairs if not p["dec"]]
note("undecidable pairs: gap median %.1f%%, max gap %.1f%%; involving a model with spread>20%%: %d of %d" % (st.median([p["gap"] for p in und]), max(p["gap"] for p in und), sum(p["spread"] > 20 for p in und), len(und)))
note("undecidable pairs with gap >= 10%%: %d ; >= 20%%: %d" % (sum(p["gap"] >= 10 for p in und), sum(p["gap"] >= 20 for p in und)))
big = sorted(und, key=lambda p: -p["gap"])[:5]
for p in big: note("  largest undecidable gap:", p["d"], p["h"], p["a"], p["b"], "gap %.1f%% spread %.1f%%" % (p["gap"], p["spread"]))

# ---------------- ECL / Traffic leaderboard with spread ----------------
SHORT = {"Nonstationary_Transformer": "Nonstat.\\ Transf."}
order = [m for m in MODELS if any((m, d, h) in canon for d in LTSF for h in H[d])]
# Both numbers in a cell are lower-better (arrows in the corner cell); bold = best mean per column.
L = ["\\setlength{\\tabcolsep}{4pt}", "\\begin{tabular}{@{}l" + "r" * 8 + "@{}}", "\\hline",
     "$\\bar m_c\\downarrow$\\,($s_c\\downarrow$) & \\multicolumn{4}{c}{ECL} & \\multicolumn{4}{c@{}}{Traffic}\\\\",
     "model (all rerun here) & " + " & ".join(str(h) for h in H["ECL"] + H["Traffic"]) + "\\\\", "\\hline"]
tie = 0; tot = 0
for i, m in enumerate(order):
    if m == MASK[0] or (i > 0 and order[i - 1] in LIT and m in MASK): L.append("\\hline")
    cellstr = []
    for d in LTSF:
        for h in H[d]:
            k = (m, d, h)
            if k not in canon: cellstr.append("--"); continue
            present = [mm for mm in order if (mm, d, h) in canon]
            best = min(present, key=lambda mm: canon[(mm, d, h)])
            v = "%.3f" % canon[k]; s = spr(seeds[k])
            txt = "%s\\,{\\small(%.1f)}" % (v, s)
            if m == best: txt = "\\textbf{%s}\\,{\\small(%.1f)}" % (v, s)
            else:
                tot += 1
                gap = 100 * (canon[k] - canon[(best, d, h)]) / canon[k]
                if gap <= max(s, spr(seeds[(best, d, h)])): txt += "$^{\\dagger}$"; tie += 1
            cellstr.append(txt)
    L.append("%s & %s\\\\" % (label(m), " & ".join(cellstr)))
L += ["\\hline", "\\end{tabular}"]
open(os.path.join(OUT, "tab_ltsf.tex"), "w", encoding="utf-8").write("\n".join(L) + "\n")
note("ltsf table: non-best entries", tot, "| undecidable against the column best (dagger)", tie)
for d in LTSF:
    for h in H[d]:
        present = [mm for mm in order if (mm, d, h) in canon]; best = min(present, key=lambda mm: canon[(mm, d, h)])
        note("  best", d, h, best, "%.4f" % canon[(best, d, h)], "spread %.1f" % spr(seeds[(best, d, h)]), "| max spread in column:", max(("%s %.1f" % (mm, spr(seeds[(mm, d, h)])) for mm in present), key=lambda s: float(s.split()[-1])))
N.close()
