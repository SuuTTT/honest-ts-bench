"""Checks added in the 2026-09-24 pass, from the same frozen record and cell selection as
make_tables_extra.py (canonical = no `config`, no `ablation`; spread = 100*(max-min)/mean):
  1. calibration of the decidability rule against Welch's t-test and the exact rank test;
  2. sign of the discrepancy per model on the 32 matched cells;
  3. the rule applied to our own two variants against their backbones (Section 4.4).
usage: python extra_checks.py   -> extra_checks.json
"""
import json, os, itertools, warnings, statistics as st
warnings.filterwarnings("ignore", category=RuntimeWarning)
from scipy.stats import ttest_ind, mannwhitneyu

HERE = os.path.dirname(os.path.abspath(__file__))
ALL = json.load(open(os.path.join(HERE, "..", "..", "code", "P07-bench-audit", "audit.json")))["results"]
canon, seeds = {}, {}
for x in ALL:
    if "config" in x or "ablation" in x:
        continue
    k = (x["model"], x["dataset"], x["pred_len"])
    canon[k] = x["mean_mse"]; seeds[k] = [v for v in x["seeds_mse"] if v is not None]
assert len(canon) == 205

# Transcription errors in the record's published values, verified against the source tables
# (verify_published.py); the frozen record is left unchanged and the corrections are applied here.
_CORR = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "code",
                                    "P07-bench-audit", "published_corrections.json")))["corrections"]
CORR = {(c["model"], c["dataset"], c["pred_len"]): c["published_value"] for c in _CORR}
spr = lambda s: 100 * (max(s) - min(s)) / (sum(s) / len(s))
mean = lambda s: sum(s) / len(s)

out = {}
# 1. calibration
cells = {}
for (m, d, h) in seeds:
    cells.setdefault((d, h), []).append(m)
n = dec = welch = both = rule_not_welch = welch_not_rule = 0
for (d, h), ms in cells.items():
    for a, b in itertools.combinations(sorted(ms), 2):
        sa, sb = seeds[(a, d, h)], seeds[(b, d, h)]
        gap = 100 * abs(mean(sa) - mean(sb)) / max(mean(sa), mean(sb))
        r = gap > max(spr(sa), spr(sb))
        pv = ttest_ind(sa, sb, equal_var=False).pvalue   # nan when both arms have zero variance
        w = bool(pv < 0.05)
        r = bool(r)
        n += 1; dec += r; welch += w; both += r and w
        rule_not_welch += r and not w; welch_not_rule += w and not r
# smallest two-sided p of the exact rank test with 3 v 3 seeds (complete separation)
p_min = mannwhitneyu([1, 2, 3], [4, 5, 6], alternative="two-sided", method="exact").pvalue
out["calibration"] = {"pairs": n, "rule_decidable": dec, "welch_p05": welch, "both": both,
                      "rule_not_welch": rule_not_welch, "welch_not_rule": welch_not_rule,
                      "rank_test_min_p_3v3": float(p_min)}
# 2. sign counts on matched cells
signs = {}
for x in ALL:
    pr = x.get("published_reference")
    if not pr:
        continue
    k = (x["model"], x["dataset"], x["pred_len"])
    p = pr.get("value") if isinstance(pr, dict) else pr
    p = CORR.get((x["model"], x["dataset"], x["pred_len"]), p)
    if k not in canon or not p:
        continue
    dl = 100 * (canon[k] - p) / p
    s = signs.setdefault(k[0], {"cells": 0, "published_better": 0, "rerun_better": 0})
    s["cells"] += 1; s["published_better" if dl > 0 else "rerun_better"] += 1
out["signs"] = signs
assert sum(v["cells"] for v in signs.values()) == 32
# 3. our variants vs their backbones, matched cells, the rule
self_ = {}
for var, base in (("SECrossformer", "Crossformer"), ("MultiRel", "iTransformer")):
    rows = []
    for (m, d, h) in seeds:
        if m != var or (base, d, h) not in seeds:
            continue
        sv, sb = seeds[(var, d, h)], seeds[(base, d, h)]
        gap = 100 * abs(mean(sv) - mean(sb)) / max(mean(sv), mean(sb))
        rows.append({"cell": f"{d}-{h}", "variant_better_mean": bool(mean(sv) < mean(sb)),
                     "decidable": bool(gap > max(spr(sv), spr(sb))), "gap": round(gap, 1),
                     "spread_var": round(spr(sv), 1), "spread_base": round(spr(sb), 1)})
    self_[f"{var}_vs_{base}"] = {"cells": len(rows),
                                 "variant_wins": sum(r["variant_better_mean"] for r in rows),
                                 "decidable_variant_wins": sum(r["variant_better_mean"] and r["decidable"] for r in rows),
                                 "decidable_backbone_wins": sum((not r["variant_better_mean"]) and r["decidable"] for r in rows),
                                 "rows": rows}
out["self"] = self_
json.dump(out, open(os.path.join(HERE, "extra_checks.json"), "w"), indent=1)
print(json.dumps({k: v for k, v in out.items() if k != "self"}, indent=1))
for k, v in self_.items():
    print(k, {kk: vv for kk, vv in v.items() if kk != "rows"})
    for r in v["rows"]:
        print("   ", r)
