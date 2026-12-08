"""Fig. 2 of the ICASSP paper: seed spread s_c on all 205 canonical cells, one row per model.

Replaces the raster fig3_instability.png, whose generator (mkfig7.py) is not in the repo, with a
vector PDF drawn from the same record and cell selection as make_tables_extra.py (canonical =
no `config`, no `ablation`; s_c = 100*(max-min)/mean over three seeds). Placed at \\linewidth,
9 pt text, TrueType fonts; the per-model medians are asserted against the values in the text.
usage: python make_fig_spread.py  -> fig_spread.pdf
"""
import json, os, statistics as st
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

HERE = os.path.dirname(os.path.abspath(__file__))
ALL = json.load(open(os.path.join(HERE, "..", "..", "code", "P07-bench-audit", "audit.json")))["results"]
spread = {}
for x in ALL:
    if "config" in x or "ablation" in x:
        continue
    s = [v for v in x["seeds_mse"] if v is not None]
    spread.setdefault(x["model"], []).append(100 * (max(s) - min(s)) / (sum(s) / len(s)))
assert sum(len(v) for v in spread.values()) == 205
med = {m: st.median(v) for m, v in spread.items()}
for m, v in {"DLinear": 0.1, "PatchTST": 0.7, "iTransformer": 0.7, "Crossformer": 7.3,
             "TimesNet": 7.4, "Autoformer": 12.1}.items():
    assert round(med[m], 1) == v, (m, med[m])
OURS = {"SECrossformer", "MultiRel", "StructMamba"}
NAME = {"Nonstationary_Transformer": "Nonstat. Transf."}
order = sorted(spread, key=lambda m: med[m])                     # most stable at the bottom

plt.rcParams.update({"font.size": 9, "pdf.fonttype": 42, "ps.fonttype": 42,
                     "font.family": "DejaVu Sans", "axes.linewidth": 0.6})
fig, ax = plt.subplots(figsize=(3.386, 2.1))
fig.subplots_adjust(left=0.415, right=0.975, top=0.89, bottom=0.185)
rng = np.random.default_rng(0)
for i, m in enumerate(order):
    v = np.array(spread[m])
    ax.scatter(v, i + rng.uniform(-0.18, 0.18, len(v)), s=11, facecolors="none",
               edgecolors="#555555", linewidths=0.6, zorder=2)
    ax.plot([med[m], med[m]], [i - 0.34, i + 0.34], color="black", lw=2.0, zorder=3)
ax.set_xscale("symlog", linthresh=1.0, linscale=0.6)
ax.set_xlim(-0.05, 160)
ax.set_xticks([0, 1, 10, 100]); ax.set_xticklabels(["0", "1", "10", "100"])
ax.set_yticks(range(len(order)))
ax.set_yticklabels([NAME.get(m, m) + (" (ours)" if m in OURS else "") for m in order])
ax.set_ylim(-0.6, len(order) - 0.4)
ax.set_xlabel("seed spread $s_c$ (%), symlog axis", labelpad=2)
ax.grid(axis="x", color="#dddddd", lw=0.5, zorder=0)
ax.tick_params(length=2, pad=2)
for sp in ("top", "right"):
    ax.spines[sp].set_visible(False)
fig.legend(handles=[Line2D([], [], ls="", marker="o", mfc="none", mec="#555555", ms=4, label="one cell"),
                    Line2D([], [], color="black", lw=2.0, label="model median")],
           loc="upper center", ncol=2, frameon=False, bbox_to_anchor=(0.66, 1.0), handlelength=1.2,
           columnspacing=1.0, handletextpad=0.4)
fig.savefig(os.path.join(HERE, "fig_spread.pdf"))
print({m: round(med[m], 1) for m in order})
