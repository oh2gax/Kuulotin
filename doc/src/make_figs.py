import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Patch

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 7.5,
    "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
    "axes.edgecolor": "#c2c2c2", "axes.linewidth": 0.6,
    "xtick.color": "#666666", "ytick.color": "#191919",
    "xtick.major.width": 0.6, "ytick.major.size": 0, "xtick.major.size": 2.5,
    "axes.labelcolor": "#666666", "pdf.fonttype": 42,
})
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, INK2, GRID = "#191919", "#666666", "#e7e7e7"

def hbars(ax, labels, values, colors, fmt, xmax, bar_h=0.56):
    y = range(len(labels))[::-1]
    for yi, v, c in zip(y, values, colors):
        # square at the baseline, rounded at the data end
        r = min(bar_h / 2 * 0.55, 0.16)
        ax.barh(yi, v, height=bar_h, color=c, linewidth=0, zorder=3)
        ax.text(v + xmax * 0.012, yi, fmt(v), va="center", ha="left", color=INK, fontsize=7.5, zorder=4)
    ax.set_yticks(list(y)); ax.set_yticklabels(labels)
    ax.set_xlim(0, xmax)
    ax.xaxis.grid(True, color=GRID, linewidth=0.6, zorder=0); ax.set_axisbelow(True)
    ax.axvline(0, color="#c2c2c2", linewidth=0.8, zorder=2)
    ax.spines["bottom"].set_visible(False)
    ax.tick_params(axis="x", length=0)

# ---------- Figure: the graphics card step ----------
fig, axes = plt.subplots(1, 2, figsize=(6.5, 1.55), gridspec_kw={"wspace": 0.55})
hw = ["CPU only", "GTX 1050 Ti 4 GB", "RTX 3050 6 GB"]
hbars(axes[0], hw, [33, 238, 2409], [BLUE]*3, lambda v: f"{v:,.0f}".replace(",", " "), 2900)
axes[0].set_title("Reading the prompt (tokens per second)", loc="left", fontsize=7.5, color=INK, pad=5)
axes[0].set_xticks([0, 1000, 2000])
axes[0].set_xticklabels(["0", "1 000", "2 000"])
hbars(axes[1], hw, [9.8, 35.6, 63.0], [BLUE]*3, lambda v: f"{v:.1f}", 76)
axes[1].set_title("Writing the answer (tokens per second)", loc="left", fontsize=7.5, color=INK, pad=5)
axes[1].set_xticks([0, 20, 40, 60])
fig.savefig("fig/gpu_step.pdf", bbox_inches="tight", pad_inches=0.02)
plt.close(fig)

# ---------- Figure: writing speed by model ----------
rows = [
    ("Llama 3.2 3B · Q4_K_M (bench)",            63.0, BLUE),
    ("Gemma 4 E4B · Q4_K_M",                      35.9, BLUE),
    ("Qwen3 8B · Q4_K_M",                         26.9, BLUE),
    ("Poro 2 8B · IQ4_XS",                        26.7, BLUE),
    ("Ministral 3 8B · IQ4_XS (bench)",           22.5, BLUE),
    ("Nemotron 3.5 Lightning 30B-A3B · IQ4_XS",   15.8, AQUA),
    ("Qwen3.6 35B-A3B · Q3_K_XL",                 14.3, AQUA),
    ("gpt-oss 20B · MXFP4",                       13.7, AQUA),
    ("Gemma 4 26B-A4B · Q4_K_XL",                 13.1, AQUA),
    ("Ministral 3 8B · Q4_K_M, first settings",    7.7, ORANGE),
    ("Gemma 4 12B · Q4_K_M (8 GB RAM)",            6.6, ORANGE),
    ("Ministral 3 14B · Q4_K_M",                   4.4, ORANGE),
]
fig, ax = plt.subplots(figsize=(6.5, 3.15))
hbars(ax, [r[0] for r in rows], [r[1] for r in rows], [r[2] for r in rows], lambda v: f"{v:.1f}", 72, bar_h=0.6)
ax.set_xticks([0, 10, 20, 30, 40, 50, 60, 70])
ax.set_xlabel("Writing speed (tokens per second), RTX 3050 6 GB", fontsize=7.5, labelpad=4)
leg = ax.legend(handles=[
    Patch(facecolor=BLUE, label="Dense model, entirely on the graphics card"),
    Patch(facecolor=AQUA, label="Mixture-of-experts model, experts in main memory"),
    Patch(facecolor=ORANGE, label="Dense model that does not fit the graphics card"),
], loc="lower right", frameon=False, fontsize=7.5, handlelength=1.1, handleheight=0.9, borderaxespad=0.2)
for t in leg.get_texts(): t.set_color(INK)
fig.savefig("fig/writing_speed.pdf", bbox_inches="tight", pad_inches=0.02)
plt.close(fig)
print("ok")

# ---------- Figure: speech segments found by the two detection models ----------
v5 = [(0,376),(389,734),(786,1502),(1519,1918),(2725,3243),(3250,3739),(3775,4699),(5320,5409),(5845,5937),(6712,6820),(7503,8196),(8200,9537),(9554,10254),(10303,11288),(11330,13280)]
v6 = [(0,379),(383,737),(738,1512),(1519,1924),(2716,3246),(3250,3729),(3762,4689),(5224,5425),(5464,5726),(5736,6987),(7375,11297),(11304,13280)]
fig, ax = plt.subplots(figsize=(6.5, 1.55))
ax.axvspan(47, 75, color="#efefef", zorder=0, linewidth=0)
ax.text(61, 1.62, "weak speaker", ha="center", va="bottom", fontsize=7, color=INK2)
for y, segs in ((1, v5), (0, v6)):
    for a, b in segs:
        ax.barh(y, (b - a) / 100 - 0.14, left=a / 100 + 0.07, height=0.46, color=BLUE, linewidth=0, zorder=3)
ax.annotate("one segment of 39 s", xy=(93.4, -0.25), xytext=(93.4, -0.78), ha="center", va="top",
            fontsize=7, color=INK2, arrowprops=dict(arrowstyle="-", color="#c2c2c2", linewidth=0.6))
ax.set_yticks([1, 0]); ax.set_yticklabels(["Silero 5.1.2", "Silero 6.2.0"])
ax.set_ylim(-1.15, 2.0); ax.set_xlim(0, 132.8)
ax.set_xticks([0, 20, 40, 60, 80, 100, 120])
ax.set_xlabel("Time in the recording (seconds)", fontsize=7.5, labelpad=3)
ax.spines["bottom"].set_visible(True); ax.spines["bottom"].set_position(("data", -1.15))
ax.tick_params(axis="x", length=2.5)
fig.savefig("fig/vad_segments.pdf", bbox_inches="tight", pad_inches=0.02)
plt.close(fig)
print("ok3")
