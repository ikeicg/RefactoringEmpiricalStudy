"""Milestone 4, questions 3 and 5: production vs test refactoring, and whether developers update the
tests when they refactor production code.

Usage: python3 m4_tests.py <datasets_dir> <git_dir> <out_dir>
  datasets_dir: refactoring-extraction/datasets (<p>/<p>_extraction.csv and <p>/run_log.txt)
  git_dir:      folder with <p>_commits.txt, <p>_files.txt and <p>_tree.txt (export_git_history.sh)
  out_dir:      tests.json, <p>_test_updates_by_size.csv, <p>_test_updates_by_family.csv,
                fig_test_updates.pdf/.png

Definitions (same rules as Section 5): bots are excluded; a file is test code when its path matches
section5_stats.is_test_path; only .java files count as code. A commit "updates the tests" when it adds,
modifies or deletes at least one test .java file. The baseline is every analyzed commit that changes
production .java files but contains no refactoring at all. The matching test of Foo.java is FooTest,
FooTests, TestFoo or FooIT (.java).
"""
import csv, json, os, sys, collections, datetime as dt
from scipy.stats import chi2_contingency
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from section5_stats import is_bot, is_test_path, kind, family

P = ["checkstyle", "mockito", "jabref"]
N = {"checkstyle": "Checkstyle", "mockito": "Mockito", "jabref": "JabRef"}
SIZES = [(1, 1, "1"), (2, 3, "2-3"), (4, 9, "4-9"), (10, 10 ** 9, "10+")]
WINDOW = 30  # days after a change in which a later update of the matching test is counted


def stem(path):
    return path.rsplit("/", 1)[-1][:-5]


def matching_names(prod_stem):
    return {prod_stem + "Test", prod_stem + "Tests", "Test" + prod_stem, prod_stem + "IT"}


def test_subject(test_stem):
    """Name of the production class a test file is about (FooTest -> Foo), or None."""
    for suf in ("Tests", "Test", "IT"):
        if test_stem.endswith(suf) and len(test_stem) > len(suf):
            return test_stem[: -len(suf)]
    if test_stem.startswith("Test") and len(test_stem) > 4:
        return test_stem[4:]
    return None


def pct(a, b):
    return round(100 * a / b, 1) if b else None


def read_files(path):
    """{commit: [(status, path), ...]} from git log --name-status output."""
    out, cur = {}, None
    for line in open(path, encoding="utf-8", errors="replace"):
        line = line.rstrip("\n")
        if line.startswith("@@"):
            cur = line[2:]; out[cur] = []
        elif line and cur:
            st, _, f = line.partition("\t")
            out[cur].append((st[:1], f))
    return out


def mh_odds_ratio(strata):
    """Mantel-Haenszel common odds ratio over 2x2 tables (a, b, c, d) = (ref&test, ref&no, base&test, base&no)."""
    num = sum(a * d / (a + b + c + d) for a, b, c, d in strata if a + b + c + d)
    den = sum(b * c / (a + b + c + d) for a, b, c, d in strata if a + b + c + d)
    return round(num / den, 2) if den else None


def main(ds, gd, out):
    os.makedirs(out, exist_ok=True)
    res, fig_data = {}, {}
    for p in P:
        rows = list(csv.DictReader(open(f"{ds}/{p}/{p}_extraction.csv", newline="", encoding="utf-8")))
        commits = [l.rstrip("\n").split("|") for l in open(f"{gd}/{p}_commits.txt", encoding="utf-8", errors="replace")]
        files = read_files(f"{gd}/{p}_files.txt")
        skipped = {l.split()[0] for l in open(f"{ds}/{p}/run_log.txt", encoding="utf-8", errors="replace")
                   if "timeout" in l or "error" in l}
        bot = {c[0] for c in commits if is_bot(c[2], c[3])}
        date = {c[0]: dt.date.fromisoformat(c[1]) for c in commits}
        order = [c[0] for c in reversed(commits)]  # oldest first

        ref_commits, prod_ref_commits, test_ref_commits = set(), set(), set()
        prod_ref_files = collections.defaultdict(set)      # commit -> stems of refactored production files
        fam_of_instance = []                                 # (commit, family, stem) of production instances
        for x in rows:
            if x["commit"] in bot:
                continue
            ref_commits.add(x["commit"])
            if kind(x) == "production":
                prod_ref_commits.add(x["commit"])
                if x["file_path"].endswith(".java"):
                    prod_ref_files[x["commit"]].add(stem(x["file_path"]))
                fam_of_instance.append((x["commit"], family(x["refactoring_type"]), x["refactoring_type"]))
            else:
                test_ref_commits.add(x["commit"])

        def java(c):
            pj = [f for s, f in files.get(c, []) if f.endswith(".java") and not is_test_path(f)]
            tj = [f for s, f in files.get(c, []) if f.endswith(".java") and is_test_path(f)]
            return pj, tj

        # ---- Q3: production vs test --------------------------------------------------------------
        inst_test = sum(1 for x in rows if x["commit"] not in bot and kind(x) == "test")
        inst_all = sum(1 for x in rows if x["commit"] not in bot)
        mods_prod = mods_test = 0
        for c in order:
            if c in bot:
                continue
            pj, tj = java(c)
            mods_prod += len(pj); mods_test += len(tj)
        tree = [l.strip() for l in open(f"{gd}/{p}_tree.txt", encoding="utf-8", errors="replace")]
        tree_java = [f for f in tree if f.endswith(".java")]
        fam_kind = collections.defaultdict(collections.Counter)
        for x in rows:
            if x["commit"] not in bot:
                fam_kind[family(x["refactoring_type"])][kind(x)] += 1
        q3 = {
            "instances": inst_all, "test_instances": inst_test, "test_instances_pct": pct(inst_test, inst_all),
            "refactoring_commits": len(ref_commits),
            "commits_production_only": len(prod_ref_commits - test_ref_commits),
            "commits_test_only": len(test_ref_commits - prod_ref_commits),
            "commits_both": len(prod_ref_commits & test_ref_commits),
            "test_share_of_java_file_changes_pct": pct(mods_test, mods_prod + mods_test),
            "test_share_of_java_files_at_snapshot_pct": pct(sum(1 for f in tree_java if is_test_path(f)), len(tree_java)),
            "test_pct_by_family": {f: pct(c["test"], c["test"] + c["production"]) for f, c in
                                   sorted(fam_kind.items(), key=lambda kv: -sum(kv[1].values()))},
        }

        # ---- Q5a: do commits with production refactorings also change test code? -----------------
        groups = {"refactoring": collections.Counter(), "baseline": collections.Counter()}
        by_size = {g: collections.defaultdict(collections.Counter) for g in groups}
        touches_test = {}
        for c in order:
            if c in bot:
                continue
            pj, tj = java(c)
            touches_test[c] = bool(tj)
            if not pj:
                continue
            if c in prod_ref_commits:
                g = "refactoring"
            elif c not in ref_commits and c not in skipped:
                g = "baseline"
            else:
                continue
            groups[g]["n"] += 1; groups[g]["test"] += bool(tj)
            label = next(l for lo, hi, l in SIZES if lo <= len(pj) <= hi)
            by_size[g][label]["n"] += 1; by_size[g][label]["test"] += bool(tj)
        a, c_ = groups["refactoring"]["test"], groups["baseline"]["test"]
        b, d = groups["refactoring"]["n"] - a, groups["baseline"]["n"] - c_
        chi2, pval, *_ = chi2_contingency([[a, b], [c_, d]])
        strata = []
        size_rows = []
        for lo, hi, l in SIZES:
            r_, b_ = by_size["refactoring"][l], by_size["baseline"][l]
            strata.append((r_["test"], r_["n"] - r_["test"], b_["test"], b_["n"] - b_["test"]))
            size_rows.append([l, r_["n"], pct(r_["test"], r_["n"]), b_["n"], pct(b_["test"], b_["n"])])
        with open(f"{out}/{p}_test_updates_by_size.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["production_java_files_changed", "refactoring_commits", "refactoring_commits_with_test_change_pct",
                        "baseline_commits", "baseline_commits_with_test_change_pct"])
            w.writerows(size_rows)
        q5 = {
            "refactoring_commits": groups["refactoring"]["n"],
            "refactoring_commits_with_test_change_pct": pct(a, a + b),
            "baseline_commits": groups["baseline"]["n"],
            "baseline_commits_with_test_change_pct": pct(c_, c_ + d),
            "chi2_p_value": float(f"{pval:.2e}"),
            "mantel_haenszel_odds_ratio_by_size": mh_odds_ratio(strata),
            "by_size": {r[0]: {"refactoring_pct": r[2], "refactoring_n": r[1], "baseline_pct": r[4], "baseline_n": r[3]}
                        for r in size_rows},
        }
        fig_data[p] = size_rows

        # ---- Q5b: is the matching test of the refactored class updated? ----------------------------
        # Walk history oldest-first, tracking which test classes exist, and when each is changed.
        existing = collections.Counter()      # test stem -> number of paths with that stem
        test_changes = collections.defaultdict(list)  # production subject stem -> dates its tests changed
        pairs = {"refactored": [], "baseline": []}   # (commit, prod stem, date)
        for c in order:
            if c in bot:
                continue
            for s, f in files.get(c, []):
                if f.endswith(".java") and is_test_path(f):
                    t = stem(f)
                    existing[t] += 1 if s == "A" else (-1 if s == "D" else 0)
                    subj = test_subject(t)
                    if subj:
                        test_changes[subj].append((date[c], c))
            pj, _ = java(c)
            for f in pj:
                st = stem(f)
                if not any(existing[m] > 0 for m in matching_names(st)):
                    continue  # no matching test class exists: cannot be updated
                if st in prod_ref_files.get(c, ()):
                    pairs["refactored"].append((c, st, date[c]))
                elif c not in ref_commits and c not in skipped:
                    pairs["baseline"].append((c, st, date[c]))
        def updated(c, st, d):
            ch = test_changes.get(st, [])
            same = any(cc == c for _, cc in ch)
            later = any(d <= dd <= d + dt.timedelta(days=WINDOW) and cc != c for dd, cc in ch)
            return same, same or later
        mt = {}
        for g, lst in pairs.items():
            s1 = s2 = 0
            for c, st, d in lst:
                x, y = updated(c, st, d)
                s1 += x; s2 += y
            mt[g] = {"file_changes_with_matching_test": len(lst), "test_updated_same_commit_pct": pct(s1, len(lst)),
                     f"test_updated_within_{WINDOW}_days_pct": pct(s2, len(lst))}
        q5["matching_test"] = mt

        # ---- Q5c: by refactoring family (production instances): does the commit change any test? ---
        fam = collections.defaultdict(collections.Counter)
        for c, f_, t in fam_of_instance:
            fam[f_]["n"] += 1; fam[f_]["test"] += touches_test.get(c, False)
        with open(f"{out}/{p}_test_updates_by_family.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["family", "production_instances", "in_commits_that_change_tests_pct"])
            for f_, cnt in sorted(fam.items(), key=lambda kv: -kv[1]["n"]):
                w.writerow([f_, cnt["n"], pct(cnt["test"], cnt["n"])])
        q5["by_family"] = {f_: pct(cnt["test"], cnt["n"]) for f_, cnt in sorted(fam.items(), key=lambda kv: -kv[1]["n"])}
        res[p] = {"q3_production_vs_test": q3, "q5_test_updates": q5}
    json.dump(res, open(f"{out}/tests.json", "w"), indent=1)

    # Figure: share of commits that also change test code, by number of production files changed
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.spines.top": False,
                         "axes.spines.right": False, "axes.edgecolor": "#52514e", "xtick.color": "#52514e",
                         "ytick.color": "#52514e", "axes.labelcolor": "#52514e"})
    fig, axes = plt.subplots(1, 3, figsize=(7.0, 2.8), sharey=True)
    for ax, p in zip(axes, P):
        rows_ = fig_data[p]
        x = range(len(rows_))
        w_ = 0.38
        ax.bar([i - w_ / 2 - 0.01 for i in x], [r[2] or 0 for r in rows_], w_, color="#2a78d6", label="Commits with production refactorings")
        ax.bar([i + w_ / 2 + 0.01 for i in x], [r[4] or 0 for r in rows_], w_, color="#8a8986", label="Other commits changing production code")
        ax.set_xticks(list(x)); ax.set_xticklabels([r[0] for r in rows_])
        ax.set_title(N[p], loc="left", fontsize=9.5, fontweight="bold", color="#0b0b0b")
        ax.set_ylim(0, 100); ax.grid(axis="y", color="#e4e3df", lw=0.6); ax.set_axisbelow(True); ax.tick_params(length=0)
    axes[0].set_ylabel("Commits that also change tests (%)")
    axes[1].set_xlabel("Production .java files changed by the commit")
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, loc="upper center", ncol=2, frameon=False, fontsize=8, bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    for ext in ("pdf", "png"):
        fig.savefig(f"{out}/fig_test_updates.{ext}", dpi=200)
    return res


if __name__ == "__main__":
    print(json.dumps(main(*sys.argv[1:4]), indent=1))
