"""Verify every published baseline value p_c used by the P07 discrepancy analysis against the source tables.

Sources (MSE columns transcribed from the arXiv PDFs, pdftotext -layout; re-checked below if the text dumps exist):
  SM  = S-Mamba, Z. Wang et al., "Is Mamba effective for time series forecasting?", arXiv:2403.11144v3
        (27 Apr 2024, latest), Table 2 "Full results of S-Mamba and baselines on traffic-related datasets",
        PDF page 7.  https://arxiv.org/abs/2403.11144v3   (v2 prints identical values; v1 has no
        Crossformer/TimesNet columns.)
  IT9 = iTransformer, Y. Liu et al., ICLR 2024, arXiv:2310.06625v4, Table 9 "Full results of the PEMS
        forecasting task", PDF page 22.  https://arxiv.org/abs/2310.06625v4

Cell set, deltas and spreads follow audit_numbers.py exactly (canonical = no `config`, no `ablation`;
m_bar = mean(seeds_mse); delta = 100 (m_bar - p) / p; s = 100 (max - min) / m_bar).  Deltas using the
record's stored `mean_mse` are reported alongside (max |difference| < 1e-4 in MSE).

usage: python verify_published.py [--smamba-txt /tmp/smamba.txt --itrans-txt /tmp/itrans.txt]
writes verify_published.json next to this script.
"""
import json, os, re, sys, statistics as st

HERE = os.path.dirname(os.path.abspath(__file__))
REC = os.path.join(HERE, "..", "..", "code", "P07-bench-audit", "audit.json")
R = json.load(open(REC, encoding="utf-8"))["results"]

PEMS = ["PEMS03", "PEMS04", "PEMS07", "PEMS08"]
H = [12, 24, 48, 96]
# MSE per (dataset) -> [h12, h24, h48, h96], transcribed from the two tables.
SM = {  # S-Mamba v3 Table 2 (column order: S-Mamba iTransformer RLinear PatchTST Crossformer TiDE TimesNet DLinear FEDformer Autoformer)
    "S-Mamba":      {"PEMS03": [0.065, 0.087, 0.133, 0.201], "PEMS04": [0.076, 0.084, 0.115, 0.137],
                     "PEMS07": [0.063, 0.081, 0.093, 0.117], "PEMS08": [0.076, 0.104, 0.167, 0.245]},
    "iTransformer": {"PEMS03": [0.071, 0.093, 0.125, 0.164], "PEMS04": [0.078, 0.095, 0.120, 0.150],
                     "PEMS07": [0.067, 0.088, 0.110, 0.139], "PEMS08": [0.079, 0.115, 0.186, 0.221]},
    "Crossformer":  {"PEMS03": [0.090, 0.121, 0.202, 0.262], "PEMS04": [0.098, 0.131, 0.205, 0.402],
                     "PEMS07": [0.094, 0.139, 0.311, 0.396], "PEMS08": [0.165, 0.215, 0.315, 0.377]},
    "TimesNet":     {"PEMS03": [0.085, 0.118, 0.155, 0.228], "PEMS04": [0.087, 0.103, 0.136, 0.190],
                     "PEMS07": [0.082, 0.101, 0.134, 0.181], "PEMS08": [0.112, 0.141, 0.198, 0.320]},
}
IT9 = {  # iTransformer Table 9 (column order: iTransformer RLinear PatchTST Crossformer TiDE TimesNet DLinear SCINet FEDformer Stationary Autoformer)
    "iTransformer": SM["iTransformer"], "Crossformer": SM["Crossformer"], "TimesNet": SM["TimesNet"],
}
SM_COL = {"S-Mamba": 0, "iTransformer": 1, "Crossformer": 4, "TimesNet": 6}
IT_COL = {"iTransformer": 0, "Crossformer": 3, "TimesNet": 5}
SRC = {"SM": "S-Mamba arXiv:2403.11144v3 Table 2, p.7",
       "IT9": "iTransformer arXiv:2310.06625v4 Table 9, p.22"}


def parse_table(path, col, start_pat):
    """Return {model: {dataset: [mse x4]}} parsed from a pdftotext -layout dump (MSE = even index)."""
    txt = open(path, encoding="utf-8", errors="ignore").read()
    txt = txt[txt.index(start_pat):]
    rows = re.findall(r"^\s*(12|24|48|96)\s+((?:\d\.\d{3}\s+){19,}\d\.\d{3})\s*$", txt, re.M)
    rows = rows[[r[0] for r in rows].index("12"):]  # skip Traffic rows (S-Mamba Table 2 starts with Traffic)
    out = {m: {} for m in col}
    for i, d in enumerate(PEMS):
        blk = rows[4 * i:4 * i + 4]
        assert [int(b[0]) for b in blk] == H, blk
        for m, c in col.items():
            out[m][d] = [float(b[1].split()[2 * c]) for b in blk]
    return out


args = sys.argv[1:]
pdf_check = {}
if "--smamba-txt" in args:
    got = parse_table(args[args.index("--smamba-txt") + 1], SM_COL, "Full results of S-Mamba and baselines on traffic")
    pdf_check["SM"] = got == {m: SM[m] for m in SM_COL}
    assert pdf_check["SM"], got
if "--itrans-txt" in args:
    got = parse_table(args[args.index("--itrans-txt") + 1], IT_COL, "Table 9: Full results of the PEMS")
    pdf_check["IT9"] = got == {m: IT9[m] for m in IT_COL}
    assert pdf_check["IT9"], got


def key(x): return (x["model"], x["dataset"], x["pred_len"])
def mean(v): return sum(v) / len(v)
def spread(v): return 100.0 * (max(v) - min(v)) / mean(v)
def r4(x): return None if x is None else round(x, 4)


C = {key(x): x for x in R if "config" not in x and "ablation" not in x}
cells = []
for x in R:
    pr = x.get("published_reference")
    if not pr or pr.get("value") in (None, 0) or key(x) not in C:
        continue
    k = key(x); m, d, h = k; c = C[k]
    p = pr["value"]; i = H.index(h)
    sm, it = SM[m][d][i], IT9[m][d][i]
    named = "IT9" if "iTransformer Table 9" in pr["source"] and "S-Mamba paper table" not in pr["source"] else "SM"
    if pr["source"] == "iTransformer paper row":
        named = "IT9"
    printed = SM[m][d][i] if named == "SM" else IT9[m][d][i]
    verdict = "match" if abs(printed - p) < 5e-7 else "mismatch"
    mbar, mstored, s = mean(c["seeds_mse"]), c["mean_mse"], spread(c["seeds_mse"])
    pc = printed  # corrected published value
    cells.append(dict(model=m, dataset=d, horizon=h, p_record=p, source_record=pr["source"],
                      named_source=SRC[named], printed_named=printed, printed_SM=sm, printed_IT9=it,
                      verdict=verdict, rerun_mean_seeds=r4(mbar), rerun_mean_mse=mstored, spread=r4(s),
                      delta_record=r4(100 * (mbar - p) / p), delta_corrected=r4(100 * (mbar - pc) / pc),
                      delta_corrected_mean_mse=r4(100 * (mstored - pc) / pc), p_corrected=pc))
cells.sort(key=lambda r: (r["model"], r["dataset"], r["horizon"]))
assert len(cells) == 32 and len({(r["model"], r["dataset"], r["horizon"]) for r in cells}) == 32


def stats(field, sel=lambda r: True):
    v = [r for r in cells if sel(r)]; ds = [r[field] for r in v]
    return dict(n=len(v), median=r4(st.median(ds)), min=r4(min(ds)), max=r4(max(ds)),
                rerun_better=sum(x < 0 for x in ds), published_better=sum(x > 0 for x in ds),
                exceed_own_spread=sum(abs(r[field]) > r["spread"] for r in v))


def block(field):
    return dict(all=stats(field), by_model={m: stats(field, lambda r, m=m: r["model"] == m)
                                            for m in ["iTransformer", "TimesNet", "Crossformer"]})


out = dict(
    sources=dict(SM="https://arxiv.org/abs/2403.11144v3 (Table 2, PDF p.7)",
                 IT9="https://arxiv.org/abs/2310.06625v4 (Table 9, PDF p.22)",
                 note="SM Table 2 and IT9 Table 9 print identical values for all 32 cells checked"),
    pdf_text_check=pdf_check,
    n_cells=len(cells), n_match=sum(r["verdict"] == "match" for r in cells),
    mismatches=[r for r in cells if r["verdict"] != "match"],
    stats_record=block("delta_record"), stats_corrected=block("delta_corrected"),
    stats_corrected_using_mean_mse=block("delta_corrected_mean_mse"),
    cells=cells)
# ---------------------------------------------------------------- widened set (sensitivity_canonical.py)
# WIDE = base canonical cells + excluded records whose `config` contains "canonical" (case-insensitive).
# p_c per key = first non-null published_reference in record order (sensitivity_canonical.py uses setdefault);
# that script's delta uses the stored mean_mse, its spread the seeds.  Both mean conventions are reported.
is_wide = lambda x: ("config" not in x and "ablation" not in x) or \
    (("config" in x or "ablation" in x) and "canonical" in str(x.get("config", "")).lower())
WC = {}
for x in R:
    if is_wide(x):
        WC[key(x)] = x
assert len(WC) == 286
wfirst = {}
for x in R:
    pr = x.get("published_reference")
    if pr and pr.get("value") not in (None, 0) and key(x) in WC:
        wfirst.setdefault(key(x), (pr["value"], pr["source"], [p2["published_reference"]["value"] for p2 in R
                                    if key(p2) == key(x) and (p2.get("published_reference") or {}).get("value")]))
base_keys = {(r["model"], r["dataset"], r["horizon"]) for r in cells}
wcells = []
for k, (p, src, allp) in sorted(wfirst.items()):
    m, d, h = k; c = WC[k]; i = H.index(h)
    named = "IT9" if src.startswith("iTransformer") else "SM"
    printed = (IT9 if named == "IT9" else SM)[m][d][i]
    mbar, mstored, s = mean(c["seeds_mse"]), c["mean_mse"], spread(c["seeds_mse"])
    wcells.append(dict(model=m, dataset=d, horizon=h, extra=k not in base_keys, cell_config=c.get("config"),
                       p_record=p, all_p_values_on_key=allp, source_record=src, named_source=SRC[named],
                       printed_named=printed, printed_other=(SM if named == "IT9" else IT9).get(m, {}).get(d, [None] * 4)[i],
                       verdict="match" if abs(printed - p) < 5e-7 else "mismatch",
                       rerun_mean_mse=mstored, rerun_mean_seeds=r4(mbar), spread=r4(s),
                       delta_record=r4(100 * (mstored - p) / p), delta_corrected=r4(100 * (mstored - printed) / printed),
                       delta_record_seeds=r4(100 * (mbar - p) / p), delta_corrected_seeds=r4(100 * (mbar - printed) / printed),
                       p_corrected=printed))
assert len(wcells) == 45 and sum(r["extra"] for r in wcells) == 13
cells_bak = cells
cells = wcells
widened = dict(
    definition="286 cells = 205 base + 81 records with 'canonical' in config; delta uses stored mean_mse as in sensitivity_canonical.py (the *_seeds variants use mean(seeds_mse)); spread from seeds",
    n_cells=len(WC), n_matched=len(wcells), n_extra=13,
    n_match=sum(r["verdict"] == "match" for r in wcells),
    extra_cells_mismatches=[r for r in wcells if r["extra"] and r["verdict"] != "match"],
    mismatches=[r for r in wcells if r["verdict"] != "match"],
    stats_record=stats("delta_record"), stats_corrected=stats("delta_corrected"),
    stats_record_seeds=stats("delta_record_seeds"), stats_corrected_seeds=stats("delta_corrected_seeds"),
    cells=wcells)
cells = cells_bak
OUTP = os.path.join(HERE, "verify_published.json")
if os.path.exists(OUTP):  # never overwrite keys already in the file; only add missing ones
    prev = json.load(open(OUTP, encoding="utf-8"))
    for kk, vv in out.items():
        assert kk not in prev or prev[kk] == vv, "existing key %s would change" % kk
    prev.setdefault("widened", widened)
    out = {**prev, **{kk: vv for kk, vv in out.items() if kk not in prev}}
else:
    out["widened"] = widened
json.dump(out, open(OUTP, "w", encoding="utf-8"), indent=1)
print("cells %d  match %d  mismatch %d" % (out["n_cells"], out["n_match"], len(out["mismatches"])))
for r in out["mismatches"]:
    print("  %-12s %s-%-3d record %.3f  printed %.3f  delta %+.1f -> %+.1f" % (
        r["model"], r["dataset"], r["horizon"], r["p_record"], r["p_corrected"], r["delta_record"], r["delta_corrected"]))
for lab in ["stats_record", "stats_corrected", "stats_corrected_using_mean_mse"]:
    print(lab, json.dumps(out[lab]))
wd = out["widened"]
print("widened: matched %d, match %d, mismatches %s" % (wd["n_matched"], wd["n_match"],
      [(r["model"], r["dataset"], r["horizon"]) for r in wd["mismatches"]]))
for lab in ["stats_record", "stats_corrected", "stats_record_seeds", "stats_corrected_seeds"]:
    print("  widened", lab, json.dumps(wd[lab]))
