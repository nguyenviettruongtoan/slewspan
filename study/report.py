"""Typeset a Word study and charts from either published or fresh results."""
import argparse
import csv
from pathlib import Path
from statistics import mean, median

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from .plot import INK, TEAL, AMBER

GAPS = (1, 4, 16)


def read(folder, name):
    with (folder / (name + ".csv")).open() as handle:
        return list(csv.DictReader(handle))


def subset(rows, **filters):
    return [row for row in rows if all(row[k] == str(v) for k, v in filters.items())]


def values(rows, key):
    return [float(row[key]) for row in rows]


def chart(rows, dest):
    fig, ax = plt.subplots(figsize=(9, 3.5), layout="constrained")
    for j, (rate, color) in enumerate([(8000, TEAL), (16000, AMBER)]):
        groups = [values(subset(rows, rate=rate, gap=g), "shrink_pct") for g in GAPS]
        centers = [mean(group) for group in groups]
        err = [[abs(fn(group) - center) for group, center in zip(groups, centers)]
               for fn in (min, max)]
        x = [i + (j - .5) * .22 for i in range(len(GAPS))]
        ax.errorbar(x, centers, yerr=err, color=color, marker="o", markersize=8,
                    capsize=5, linewidth=2, linestyle="none", label=f"{rate // 1000} kHz")
        for pos, m, group in zip(x, centers, groups):
            ax.text(pos, max(group) + 2, f"{m:.1f}%", ha="center", color=color, weight="bold")
    ax.set_xticks(range(3), ["One sample", "4 samples", "16 samples"])
    ax.set_ylabel("Width reduction (%)")
    ax.set_title("Joint optimization vs. independent projections", loc="left",
                 color=INK, fontsize=14, weight="bold", pad=10)
    ax.set_ylim(-3, 53)
    ax.set_xlim(-.48, 2.48)
    ax.grid(axis="y", alpha=.2)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.legend(loc="upper left", frameon=False, ncol=2)
    fig.savefig(dest, dpi=180)
    plt.close(fig)


def table(doc, headers, rows):
    grid = doc.add_table(rows=0, cols=len(headers))
    for i, row in enumerate([headers, *rows]):
        for cell, label in zip(grid.add_row().cells, row):
            bg = OxmlElement("w:shd")
            bg.set(qn("w:fill"), "15354C" if i == 0 else ("E7F4F0" if i % 2 else "F1F5F8"))
            cell._tc.get_or_add_tcPr().append(bg)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(3)
            p.paragraph_format.space_after = Pt(3)
            run = p.add_run(str(label))
            run.bold = i == 0
            run.font.size = Pt(9)
            run.font.color.rgb = RGBColor.from_string("FFFFFF" if i == 0 else "15354C")


def report(folder):
    rows = read(folder, "measurements")
    scale = read(folder, "scaling")
    raw = read(folder, "sensitivity")
    violation = read(folder, "violation")[0]
    chart(rows, folder / "reduction.png")
    doc = Document()
    section = doc.sections[0]
    section.page_height = Inches(11.69)
    section.page_width = Inches(8.27)
    section.left_margin = section.right_margin = Inches(.82)
    section.top_margin = section.bottom_margin = Inches(.85)
    regular = doc.styles["Normal"]
    regular.font.name = "Calibri"
    regular.font.size = Pt(11)
    regular.font.color.rgb = RGBColor.from_string("15354C")
    regular.paragraph_format.space_after = Pt(8)
    regular.paragraph_format.line_spacing = 1.15
    for style, size, color in [("Heading 1", 22, "15354C"), ("Heading 2", 14, "007567")]:
        doc.styles[style].font.size = Pt(size)
        doc.styles[style].font.color.rgb = RGBColor.from_string(color)
    section.header.paragraphs[0].text = "SLEWSPAN     /     DIGITAL SIGNAL PROCESSING                                     C++20"
    footer = section.footer.paragraphs[0]
    footer.add_run("FIR audit     •     Integer extrema and attainable paths                                    ")
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    footer._p.append(field)
    para = doc.add_paragraph

    def page(title):
        doc.add_page_break()
        doc.add_heading(title, level=1)

    def sub(title):
        doc.add_heading(title, level=2)

    doc.add_heading("What can a missing burst change?", level=1)
    para("A gap in a recording can affect several samples after rate conversion. A single fill produces "
         "one answer. For auditing, we ask how far that answer could move under a declared bound on "
         "adjacent PCM16 differences. Each endpoint comes with a complete possible input.")
    doc.add_picture(str(folder / "envelope.png"), width=Inches(6.55))
    para("Figure 1. A generated two-gap input. The dashed line selects output 17. The two lower "
         "paths agree with the observations and reach the two endpoints at this output. "
         "The second gap lies beyond its support, so a common feasible continuation suffices.")
    sub("Research question")
    para("A negative filter tap rewards low values when its positive neighbor rewards high values. "
         "Can independent coordinate extrema exaggerate the effect of long gaps? The signed objective "
         "makes alternating choices expensive under a slew bound. We expect little gain for isolated losses.")
    group = subset(rows, gap=16)
    para(f"The mean reduction for 16-sample bursts was {mean(values(group, 'shrink_pct')):.2f}%. "
         "The reduction vanished for isolated losses. Linear interpolation achieved lower mean RMSE "
         "than the envelope midpoint on 16-sample bursts. Worst-case and empirical error are different objectives.")

    page("The attainable interval")
    sub("Model and filter")
    para("Each observed xᵢ is fixed. Each missing xᵢ ranges over the integers from −32768 to 32767. "
         "All neighbors satisfy |xᵢ − xᵢ₋₁| ≤ S. For one row w, optimize Σ wᵢ xᵢ and divide by 2²⁰. "
         "The row uses a Hann-windowed sinc centered at m·Fin/Fout, with normalized cutoff "
         "0.92 min(1, Fout/Fin). Round taps, correct the residual at the floor of the center, "
         "then drop out-of-bounds taps for zero extension. The slew constraint ends at the signal edge.")
    sub("Projection and extension")
    para("Sweep forward, intersecting each box with the previous reachable interval enlarged by S. "
         "An integer interval expanded this way is exactly the union of the allowed next values. "
         "An empty intersection proves inconsistency. Repeat from the right on the forward boxes. "
         "Every survivor has a compatible prefix and suffix, which meet at that value.")
    para("Within the row support retain the adjacent constraints. Every feasible local path extends "
         "to a full path by clamping each outside neighbor to its tightened interval. This works "
         "because each local endpoint has an extension and a closest neighbor always lies within S.")
    sub("Discrete concavity")
    para("Let Fᵢ(v) be the best prefix score ending at v in the tightened box. Initialize F₀(v) = w₀v. "
         "Then Fᵢ(v) = wᵢv + max Fᵢ₋₁(u) over reachable u with |u − v| ≤ S.")
    para("The initial differences are constant. For a concave profile, a sliding maximum follows the "
         "rising arm, crosses a plateau extended by 2S, then follows the falling arm. Its first "
         "differences gain 2S zeros at the peak. Clipping preserves their order and adding a linear "
         "term shifts them uniformly. Induction yields at most one additional slope run per tap.")
    para("Store one prefix maximizer per step. On the reverse pass clamp that maximizer into the "
         "allowed predecessor window. Concavity makes the clamped point optimal, including ties. "
         "Repeat with negated weights for the minimum. At K taps the vector implementation takes "
         "O(K²) time and O(K) temporary space after O(N) track preprocessing. Each full witness costs O(N).")

    page("Paired study design")
    sub("Filter selection on a synthetic frequency grid")
    para("We keep the smallest tested radius with peak passband gain error and stopband gain below "
         "0.01 at both rates. The grid uses 257 frequencies relative to input Nyquist, 32 phases "
         "from output indices 80–111, passband up to 0.7 and stopband from 1.2 times output Nyquist. "
         "Radius 24 passes this finite check. The grid leaves the transition band unscored.")
    table(doc, ["Output Hz", "Radius", "Pass error", "Stop gain"],
          [[r[k] for k in ("out_hz", "radius", "pass_error", "stop_gain")] for r in read(folder, "pilot")])
    sub("Controlled inputs")
    para("Five non-overlapping 4096-sample windows per source begin at 12000 + 14500j, j = 0…4. "
         "Sources are a trumpet, a humpback recording and a generated sweep sampled at 22050 Hz. "
         "A causal limiter clamps each increment to ±1024 before erasure. The target is this "
         "processed signal. The slew bound is fixed by construction throughout the controlled study.")
    for name in ("trumpet", "glacier", "sweep"):
        changed = mean(values(subset(rows, track=name), "limited_samples"))
        para(f"{name.capitalize()}    /    {changed:.1f} of 4096 samples changed per window on average.")
    sub("Pairing and leakage")
    para("Seeds 113, 271, 389, 503 and 619 choose one interior burst per block of 32 times the gap "
         "length. Each window loses 128 values. All methods share each mask, phase and quantized row. "
         "The reference uses the complete limited track. Predictors see observed entries only. "
         "Rate, gap and source comparisons reuse masks, so the rows are dependent. Results summarize "
         "these specific windows and two rates. A disjoint follow-up examines unmodified recordings.")

    page("Where the joint constraint helps")
    doc.add_picture(str(folder / "reduction.png"), width=Inches(6.55))
    para("Figure 2. Dots show mean reductions per recording window and rate. Bars span the minimum "
         "and maximum across 15 cases per dot. Each reduction is one minus the ratio of summed widths.")
    sub("Ablation of interval constraints")
    summary = []
    for gap in GAPS:
        cases = subset(rows, gap=gap)
        widths = [mean(values(cases, k + "_width")) for k in ("amp", "past", "marginal", "joint")]
        summary.append([gap, *[f"{v:.1f}" for v in widths], int(sum(values(cases, "strict")))])
    table(doc, ["Gap", "PCM only", "Forward", "Two-way", "Joint", "Narrower"], summary)
    para("Widths use PCM units. Average over rows with nonzero amplitude-only width within each "
         "case, then weight cases equally. The last column counts strictly narrower outputs versus "
         "two-way projections. Isolated unknowns are conditionally independent given their neighbors.")
    para(f"Across {len(rows)} runs, {int(sum(values(rows, 'missed')))} of "
         f"{int(sum(values(rows, 'outputs'))):,} outputs fell outside the joint envelope. "
         "Coverage uses all outputs. The complete reference shares the FIR implementation. "
         "Independent checks include brute-force optimization and a dense dynamic program.")
    sub("Point prediction as a separate objective")
    table(doc, ["Gap", "Zero fill", "Linear", "Midpoint"],
          [[gap, *[f"{mean(values(subset(rows, gap=gap), k + '_rmse')):.2f}"
                   for k in ("zero", "linear", "midpoint")]] for gap in GAPS])
    para("Mean per-case RMSE on the same affected outputs. Linear interpolation rounds to integer "
         "PCM before filtering. The real midpoint minimizes worst-case absolute error separately "
         "for each output. The vector of midpoints need not arise from any single input.")

    page("Stress tests and boundaries")
    sub("Unmodified recordings and a hidden violation")
    summary = []
    for step in (1024, 4096, 16384, 65535):
        group = subset(raw, slew=step)
        valid = subset(group, feasible=1)
        summary.append([step, len(group), len(valid), int(sum(values(valid, "missed"))),
                        f"{mean(values(valid, 'width')):.1f}"])
    table(doc, ["Slew", "Cases", "Feasible", "Misses", "Width"], summary)
    para("Exploratory follow-up on 16-sample gaps at 16 kHz. Five windows per recording start at "
         "85000 + 5500j. The last two columns use accepted cases only. Changing the accepted set "
         "precludes a paired width comparison across the whole grid. The hidden track is checked "
         "after inference. Rejection catches observable contradictions.")
    para(f"A 30000-unit hidden impulse surrounded by zeros passed the observation check at S = 1024. "
         f"It caused {violation['missed']} misses among {violation['outputs']} outputs. "
         "The guarantee requires an independently justified physical or processing constraint.")
    sub("Timing and independent reference")
    group = subset(scale, taps=49)
    table(doc, ["Values per box", "Slope runs (µs)", "Dense deque (µs)"],
          [[width, *[f"{median(values(subset(group, width=width), k)):.3f}"
                     for k in ("profile_us", "dense_us")]] for width in (4, 256, 65536)])
    para("Median of five batch means per maximum over five FIR phases. Each coordinate shares "
         "the same full box, with S = max(1, width/64) using integer division. Dense DP computes "
         "every feasible value using a sliding maximum deque. Both solvers include allocations "
         "and score checks. This synthetic workload favors compression. Real observed samples "
         "collapse many boxes and dense implementations can exploit this.")
    para(f"Median CLI time was {median(values(rows, 'elapsed_ms')):.2f} ms across the controlled study "
         "including startup, file reading, all four envelopes and CSV capture. Timings depend on host "
         "load. The program is offline. Each endpoint concerns one output before clipping or rounding.")
    sub("Sources and reproduction")
    para("Mihai Sorohan, Jazz Trumpet Loops Pack, CC BY 3.0. Chris Gabriele, NPS Glacier Bay, "
         "public domain. Ogg versions from github.com/librosa/data. See README for attribution links, "
         "the paired rerun commands, dependencies and related implementations. CSV files alongside "
         "this document contain all run-level results.")
    doc.save(folder / "study.docx")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    report(parser.parse_args().folder)
