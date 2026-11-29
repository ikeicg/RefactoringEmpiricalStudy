"""RQ2 results: agreement between the two labelers, motivations, and their association with refactoring kinds.

Usage: python3 rq2_results.py <labels_dir> <datasets_dir> <out_dir>
  labels_dir:   rq2_labels_labelerA.xlsx (all 300 commits: AI-suggested labels reviewed and corrected by a
                team member; the column 'AI suggestion (do not edit)' keeps the original suggestion),
                rq2_labels_labelerB.xlsx (a second team member's independent labels, for all or a subset of
                the commits), and, after the disagreements are discussed, rq2_disagreements.xlsx
  datasets_dir: refactoring-extraction/datasets (to get the refactoring families of each sampled commit)
  out_dir:      rq2_agreement.json, rq2_disagreements.xlsx (to resolve), and once resolved
                rq2_labels_final.csv, rq2_results.json

Step 1 (two labeler files only): Cohen's kappa on the primary motivation over the commits labeled by
both, how many AI suggestions labeler A changed, and a sheet listing every commit where the labelers
disagree, with an empty 'Agreed' column for the team to fill after discussion.
Step 2 (after 'Agreed' is filled): final motivation per commit = labeler A's label, replaced by the
'Agreed' value where the two labelers disagreed; distribution per project; families x motivations (commit counts),
chi-square test and Cramer's V.
"""
import csv, json, os, sys, collections
from openpyxl import load_workbook, Workbook
from openpyxl.styles import Font, PatternFill
from scipy.stats import chi2_contingency, fisher_exact

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from section5_stats import family, kind

CATS = ["Feature", "Bug fix", "Design / code smell", "Readability / naming", "Static analysis / conventions",
        "API / dependency / platform", "Testing", "Performance", "Unknown"]


def read_labels(path):
    ws = load_workbook(path, data_only=True)["Labels"]
    hdr = [c.value for c in ws[1]]
    i = {h: k for k, h in enumerate(hdr)}
    out = {}
    for row in ws.iter_rows(min_row=2, values_only=True):
        if row[i["id"]]:
            ai = i.get("AI suggestion (do not edit)")
            out[row[i["id"]]] = {"project": row[i["project"]], "primary": (row[i["Primary motivation"]] or "").strip(),
                                 "ai": (row[ai] or "").strip() if ai is not None else "",
                                 "secondary": (row[i["Secondary motivation"]] or "").strip(),
                                 "evidence": (row[i["Evidence"]] or "").strip(), "subject": row[i["subject"]]}
    return out


def cohen_kappa(a, b, cats):
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = collections.Counter(a), collections.Counter(b)
    pe = sum(ca[c] * cb[c] for c in cats) / (n * n)
    return round((po - pe) / (1 - pe), 3) if pe < 1 else 1.0, round(100 * po, 1)


def kappa_label(k):  # Landis and Koch (1977)
    return ("poor" if k < 0 else "slight" if k <= .2 else "fair" if k <= .4 else "moderate" if k <= .6
            else "substantial" if k <= .8 else "almost perfect")


def main(ld, ds, out):
    os.makedirs(out, exist_ok=True)
    A = read_labels(f"{ld}/rq2_labels_labelerA.xlsx")
    B = read_labels(f"{ld}/rq2_labels_labelerB.xlsx")
    missing = [i for i in sorted(A) if not A[i]["primary"]]
    if missing:
        print(f"Labeler A has {len(missing)} commits without a label (e.g. {missing[:5]}); finish them first.")
        return
    ids = sorted(i for i in B if B[i]["primary"])  # commits labeled by both
    if len(ids) < len(B):
        print(f"Note: labeler B left {len(B) - len(ids)} of {len(B)} commits empty; they are not compared.")
    bad = [(i, x) for i in A for x in (A[i]["primary"], B.get(i, {}).get("primary", "")) if x and x not in CATS]
    if bad:
        print("Labels outside the category list:", bad[:10]); return
    a = [A[i]["primary"] for i in ids]; b = [B[i]["primary"] for i in ids]
    agr = {"commits_labeled_by_a": len(A), "commits_compared": len(ids)}
    agr["kappa"], agr["observed_agreement_pct"] = cohen_kappa(a, b, CATS)
    agr["kappa_interpretation"] = kappa_label(agr["kappa"])
    if any(A[i]["ai"] for i in A):
        changed = [i for i in A if A[i]["ai"] and A[i]["primary"] != A[i]["ai"]]
        agr["ai_suggestions_changed_by_reviewer"] = len(changed)
        agr["ai_suggestions_changed_pct"] = round(100 * len(changed) / len(A), 1)
        ka, pa = cohen_kappa([A[i]["ai"] for i in ids], b, CATS)
        agr["kappa_ai_suggestion_vs_labeler_b"] = ka
    for p in ("checkstyle", "mockito", "jabref"):
        sel = [k for k, i in enumerate(ids) if A[i]["project"] == p]
        if sel:
            k, po = cohen_kappa([a[s] for s in sel], [b[s] for s in sel], CATS)
            agr[p] = {"compared": len(sel), "kappa": k, "observed_agreement_pct": po}
    agr["confusions"] = collections.Counter(f"{x} / {y}" for x, y in zip(a, b) if x != y).most_common(10)
    json.dump(agr, open(f"{out}/rq2_agreement.json", "w"), indent=1)
    print(json.dumps(agr, indent=1))

    dis_path = f"{out}/rq2_disagreements.xlsx"
    agreed = {}
    if os.path.exists(dis_path):
        ws = load_workbook(dis_path, data_only=True).active
        for row in ws.iter_rows(min_row=2, values_only=True):
            if row[0] and row[5]:
                agreed[row[0]] = row[5].strip()
    else:
        wb = Workbook(); ws = wb.active; ws.title = "Disagreements"
        ws.append(["id", "project", "subject", "Labeler A", "Labeler B", "Agreed (fill after discussion)"])
        for c in ws[1]:
            c.font = Font(name="Arial", bold=True)
        ws["F1"].fill = PatternFill("solid", fgColor="FFF2CC")
        for i, x, y in zip(ids, a, b):
            if x != y:
                ws.append([i, A[i]["project"], A[i]["subject"], x, y, ""])
        for col, w in zip("ABCDEF", (6, 11, 70, 26, 26, 28)):
            ws.column_dimensions[col].width = w
        wb.save(dis_path)
        print(f"Wrote {dis_path}: resolve each row together, fill 'Agreed', then run this script again.")
        return
    final = {i: A[i]["primary"] for i in A}
    for i, x, y in zip(ids, a, b):
        if x != y:
            final[i] = agreed.get(i)
    if any(v is None for v in final.values()):
        print("Some disagreements have no 'Agreed' label yet:", [i for i, v in final.items() if v is None][:10]); return

    # families of each sampled commit (production + test instances)
    sample = {r["id"]: r for r in csv.DictReader(open(f"{os.path.dirname(os.path.abspath(__file__))}/../data/section6_2_rq2/rq2_labeling_sample.csv", encoding="utf-8"))}
    ids = sorted(A)
    want = {sample[i]["commit"]: i for i in ids}
    fams = collections.defaultdict(set)
    for p in ("checkstyle", "mockito", "jabref"):
        for x in csv.DictReader(open(f"{ds}/{p}/{p}_extraction.csv", newline="", encoding="utf-8")):
            if x["commit"] in want:
                fams[want[x["commit"]]].add(family(x["refactoring_type"]))
    with open(f"{out}/rq2_labels_final.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "project", "commit", "labeler_a_reviewed", "labeler_b", "final_motivation", "secondary_a", "secondary_b",
                    "evidence_a", "evidence_b", "families"])
        for i in ids:
            bi = B.get(i, {})
            w.writerow([i, A[i]["project"], sample[i]["commit"], A[i]["primary"], bi.get("primary", ""), final[i],
                        A[i]["secondary"], bi.get("secondary", ""), A[i]["evidence"], bi.get("evidence", ""),
                        "; ".join(sorted(fams[i]))])
    res = {"agreement": agr, "distribution": {}}
    for p in ("all", "checkstyle", "mockito", "jabref"):
        sel = [i for i in ids if p == "all" or A[i]["project"] == p]
        c = collections.Counter(final[i] for i in sel)
        res["distribution"][p] = {k: [c[k], round(100 * c[k] / len(sel), 1)] for k in CATS}
    # association: for each family, motivation mix of commits that contain it (known motivations only)
    known = [i for i in ids if final[i] != "Unknown"]
    cats = [k for k in CATS if k != "Unknown" and any(final[i] == k for i in known)]
    fam_list = sorted({f for i in known for f in fams[i]})
    table = {f: collections.Counter(final[i] for i in known if f in fams[i]) for f in fam_list}
    res["family_x_motivation"] = {f: {k: table[f][k] for k in cats} for f in fam_list}
    # chi-square on commits' dominant family (one family per commit, to keep counts independent)
    dom = {}
    for p in ("checkstyle", "mockito", "jabref"):
        for x in csv.DictReader(open(f"{ds}/{p}/{p}_extraction.csv", newline="", encoding="utf-8")):
            if x["commit"] in want:
                dom.setdefault(want[x["commit"]], collections.Counter())[family(x["refactoring_type"])] += 1
    dom = {i: c.most_common(1)[0][0] for i, c in dom.items()}
    rows_f = sorted({dom[i] for i in known})
    m = [[sum(1 for i in known if dom[i] == f and final[i] == k) for k in cats] for f in rows_f]
    m = [r for r in m if sum(r) >= 5]  # drop families with fewer than 5 commits
    cols = [j for j in range(len(cats)) if sum(r[j] for r in m) > 0]
    m = [[r[j] for j in cols] for r in m]
    chi2, pv, dof, expected = chi2_contingency(m)
    low_expected = sum(1 for r in expected for e in r if e < 5) / (len(expected) * len(expected[0]))
    n = sum(map(sum, m))
    res["dominant_family_chi2"] = {"chi2": round(chi2, 2), "dof": dof, "p_value": float(f"{pv:.2e}"),
                                   "cramers_v": round((chi2 / (n * (min(len(m), len(m[0])) - 1))) ** 0.5, 3), "n": n,
                                   "cells_with_expected_below_5_pct": round(100 * low_expected, 1)}
    # per family and motivation: is the motivation more (or less) frequent in commits that contain the
    # family than in commits that do not? Fisher's exact test, Holm correction over all tested pairs.
    # Tested: families in >= 15 known commits, motivations of >= 15 commits (avoids empty cells).
    fam_n = {f: sum(1 for i in known if f in fams[i]) for f in fam_list}
    mot_n = {k: sum(1 for i in known if final[i] == k) for k in cats}
    tests = []
    for f in fam_list:
        if fam_n[f] < 15:
            continue
        for k in cats:
            if mot_n[k] < 15:
                continue
            a_ = sum(1 for i in known if f in fams[i] and final[i] == k); b_ = fam_n[f] - a_
            c_ = mot_n[k] - a_; d_ = len(known) - fam_n[f] - c_
            orr, pv = fisher_exact([[a_, b_], [c_, d_]])
            tests.append({"family": f, "motivation": k, "commits_with_family": fam_n[f],
                          "share_with_family_pct": round(100 * a_ / fam_n[f], 1),
                          "share_without_family_pct": round(100 * c_ / (c_ + d_), 1) if c_ + d_ else None,
                          "odds_ratio": None if orr == float("inf") else round(orr, 2), "p": pv})
    m_ = len(tests)
    for rank, t in enumerate(sorted(tests, key=lambda t: t["p"])):
        t["p_holm"] = (m_ - rank) * t["p"]  # Holm step-down factor
    run = 0.0
    for t in sorted(tests, key=lambda t: t["p"]):  # enforce monotone Holm-adjusted p-values
        run = max(run, t["p_holm"]); t["p_holm"] = float(f"{min(1.0, run):.3g}"); t["p"] = float(f"{t['p']:.3g}")
    res["family_motivation_tests"] = sorted(tests, key=lambda t: t["p"])
    res["groups"] = {p: {"part_of_other_work_pct": round(100 * sum(1 for i in ids if (p == "all" or A[i]["project"] == p) and final[i] in ("Feature", "Bug fix", "API / dependency / platform")) / sum(1 for i in ids if p == "all" or A[i]["project"] == p), 1),
                         "quality_driven_pct": round(100 * sum(1 for i in ids if (p == "all" or A[i]["project"] == p) and final[i] in ("Design / code smell", "Readability / naming", "Static analysis / conventions", "Testing", "Performance")) / sum(1 for i in ids if p == "all" or A[i]["project"] == p), 1)}
                     for p in ("all", "checkstyle", "mockito", "jabref")}
    # commit size: are larger refactoring commits more often quality-driven? (>= 10 instances vs fewer)
    quality = {"Design / code smell", "Readability / naming", "Static analysis / conventions", "Testing", "Performance"}
    big = [i for i in ids if int(sample[i]["refactorings"]) >= 10]
    small = [i for i in ids if int(sample[i]["refactorings"]) < 10]
    size = {}
    for name, grp in (("10_or_more", big), ("fewer_than_10", small)):
        size[name] = {"commits": len(grp),
                      "quality_driven_pct": round(100 * sum(final[i] in quality for i in grp) / len(grp), 1),
                      "design_pct": round(100 * sum(final[i] == "Design / code smell" for i in grp) / len(grp), 1),
                      "part_of_other_work_pct": round(100 * sum(final[i] in ("Feature", "Bug fix", "API / dependency / platform") for i in grp) / len(grp), 1)}
    qa = sum(final[i] in quality for i in big); qc = sum(final[i] in quality for i in small)
    da = sum(final[i] == "Design / code smell" for i in big); dc = sum(final[i] == "Design / code smell" for i in small)
    size["fisher_quality_driven"] = {"odds_ratio": round(fisher_exact([[qa, len(big) - qa], [qc, len(small) - qc]])[0], 2),
                                     "p": float(f"{fisher_exact([[qa, len(big) - qa], [qc, len(small) - qc]])[1]:.3g}")}
    size["fisher_design"] = {"odds_ratio": round(fisher_exact([[da, len(big) - da], [dc, len(small) - dc]])[0], 2),
                             "p": float(f"{fisher_exact([[da, len(big) - da], [dc, len(small) - dc]])[1]:.3g}")}
    res["by_commit_size"] = size
    json.dump(res, open(f"{out}/rq2_results.json", "w"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:4])
