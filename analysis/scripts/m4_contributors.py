"""Milestone 4, question 2: who refactors, how evenly, and who performs the design-level refactorings.

Usage: python3 m4_contributors.py <datasets_dir> <commits_dir> <out_dir>
  datasets_dir: refactoring-extraction/datasets (contains <project>/<project>_extraction.csv)
  commits_dir:  folder with <project>_commits.txt (git log --no-merges: hash|date|name|email)
  out_dir:      contributors.json, <project>_contributors.csv, fig_contributors_lorenz.pdf/.png

Developers are merged across name/e-mail aliases and bots are excluded, exactly as in Section 5.6.
"Design-level" refactorings move features between classes or change the class hierarchy (DESIGN below,
following two chapters of Fowler's catalogue, plus Move Class and Move Package), i.e. the refactorings
that significantly affect the design. They are counted in production code only: moving test classes does not change the design. Murphy-Hill levels (section5_activity.py) are reported as well.
"""
import csv, json, os, sys, collections
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from section5_stats import identities, is_bot, kind  # same identity, bot and test rules as Section 5
from section5_activity import level  # same Murphy-Hill levels as Section 5.4

P = ["checkstyle", "mockito", "jabref"]
N = {"checkstyle": "Checkstyle", "mockito": "Mockito", "jabref": "JabRef"}

# Fowler's catalogue: "Moving Features Between Objects" and "Dealing with Generalization", plus Move Class and
# Move Package (moving code between packages). Combined types count when they contain one of these.
DESIGN = {
    "Move Method", "Move Attribute", "Extract Class", "Inline Class",
    "Pull Up Method", "Pull Up Attribute", "Push Down Method", "Push Down Attribute",
    "Extract Superclass", "Extract Subclass", "Extract Interface", "Collapse Hierarchy",
    "Move Class", "Move Package",
    "Move And Rename Method", "Move And Rename Attribute", "Move And Rename Class",
    "Extract And Move Method", "Move And Inline Method",
}


def gini(values):
    """Gini coefficient: 0 = everyone contributes equally, 1 = one person does everything."""
    v = sorted(values)
    n, s = len(v), sum(v)
    if n == 0 or s == 0:
        return None
    cum = sum((i + 1) * x for i, x in enumerate(v))
    return round((2 * cum) / (n * s) - (n + 1) / n, 3)


def lorenz(values):
    """Share of the total held by the top x% of developers (descending), for the figure."""
    v = sorted(values, reverse=True)
    s = sum(v)
    xs, ys, acc = [0.0], [0.0], 0
    for i, x in enumerate(v, 1):
        acc += x
        xs.append(100 * i / len(v)); ys.append(100 * acc / s)
    return xs, ys


def spearman(a, b):
    def ranks(x):
        order = sorted(range(len(x)), key=lambda i: x[i])
        r = [0.0] * len(x)
        i = 0
        while i < len(x):
            j = i
            while j + 1 < len(x) and x[order[j + 1]] == x[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2 + 1
            i = j + 1
        return r
    ra, rb = ranks(a), ranks(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    va = sum((x - ma) ** 2 for x in ra) ** 0.5
    vb = sum((y - mb) ** 2 for y in rb) ** 0.5
    return round(cov / (va * vb), 3)


def pct(a, b):
    return round(100 * a / b, 1) if b else 0.0


def main(ds, cm, out):
    os.makedirs(out, exist_ok=True)
    res, curves = {}, {}
    for p in P:
        rows = list(csv.DictReader(open(f"{ds}/{p}/{p}_extraction.csv", newline="", encoding="utf-8")))
        commits = [l.rstrip("\n").split("|") for l in open(f"{cm}/{p}_commits.txt", encoding="utf-8", errors="replace")]
        uf = identities([(c[2], c[3]) for c in commits] + [(x["author_name"], x["author_email"]) for x in rows])
        key = lambda name: uf.find("n:" + name.strip().lower())
        bots = {key(c[2]) for c in commits if is_bot(c[2], c[3])}
        names = collections.defaultdict(collections.Counter)
        commits_by = collections.Counter()
        years = collections.defaultdict(set)
        for h, d, name, email in commits:
            a = key(name)
            if a in bots:
                continue
            commits_by[a] += 1
            names[a][name.strip()] += 1
        inst, design, lv, prod = (collections.Counter() for _ in range(4))
        rcommits = collections.defaultdict(set)
        dcommits = collections.defaultdict(set)
        for x in rows:
            a = key(x["author_name"])
            if a in bots:
                continue
            inst[a] += 1
            rcommits[a].add(x["commit"])
            years[a].add(x["commit_date"][:4])
            lv[(a, level(x["refactoring_type"]))] += 1
            if kind(x) == "production":
                prod[a] += 1
            if x["refactoring_type"] in DESIGN and kind(x) == "production":
                design[a] += 1
                dcommits[a].add(x["commit"])
        devs = list(commits_by)
        tot_i, tot_d, tot_c = sum(inst.values()), sum(design.values()), sum(commits_by.values())
        tot_rc = sum(len(s) for s in rcommits.values())
        top = [a for a, _ in inst.most_common()]
        top_rc = sorted(rcommits, key=lambda a: -len(rcommits[a]))
        top_d = [a for a, _ in design.most_common()]
        def disp(a):
            """Most used author name; an e-mail address used as a name is not published."""
            n = names[a].most_common(1)[0][0] if names[a] else "unknown"
            return "[e-mail used as name]" if "@" in n else n

        def share(counter, who):
            return pct(sum(counter[a] for a in who), sum(counter.values()))

        r = {
            "developers": len(devs),
            "refactoring_developers": len(inst),
            "design_developers": len(design),
            "instances": tot_i, "design_instances": tot_d, "design_pct_of_instances": pct(tot_d, tot_i),
            "gini_commits": gini([commits_by[a] for a in devs]),
            "gini_refactoring_instances": gini([inst[a] for a in devs]),
            "gini_refactoring_commits": gini([len(rcommits[a]) for a in devs]),
            "gini_design_instances": gini([design[a] for a in devs]),
            "gini_design_commits": gini([len(dcommits[a]) for a in devs]),
            "design_commits": sum(len(v) for v in dcommits.values()),
            "top1_design_dev_share_of_design_commits": pct(len(dcommits[top_d[0]]) if top_d else 0,
                                                          sum(len(v) for v in dcommits.values())),
            "spearman_commits_vs_refactorings": spearman([commits_by[a] for a in devs], [inst[a] for a in devs]),
            "top1_share_commits": share(commits_by, commits_by.most_common(1) and [commits_by.most_common(1)[0][0]]),
            "top1_share_instances": share(inst, top[:1]),
            "top1_share_design": share(design, top_d[:1]),
            "top3_share_instances": share(inst, top[:3]),
            "top3_share_design": share(design, top_d[:3]),
            "top3_refactorers_share_of_design": share(design, top[:3]),
            "top3_refactorers_share_of_commits": share(commits_by, top[:3]),
            "same_person_tops_instances_and_design": bool(top_d) and top[0] == top_d[0],
            "top3_by_instances_in_top3_by_design": len(set(top[:3]) & set(top_d[:3])),
            "top10_share_refactoring_commits": pct(sum(len(rcommits[a]) for a in top_rc[:10]), tot_rc),
        }
        table = []
        for a in top[:10]:
            table.append({
                "developer": disp(a),
                "refactorings": inst[a], "refactorings_pct": pct(inst[a], tot_i),
                "refactoring_commits": len(rcommits[a]), "refactoring_commits_pct": pct(len(rcommits[a]), tot_rc),
                "commits_pct": pct(commits_by[a], tot_c),
                "design": design[a], "design_pct": pct(design[a], tot_d),
                "design_pct_of_own_production": pct(design[a], prod[a]),
                "high_pct": pct(lv[(a, "high")], inst[a]), "medium_pct": pct(lv[(a, "medium")], inst[a]),
                "low_pct": pct(lv[(a, "low")], inst[a]),
                "production_pct": pct(prod[a], inst[a]),
                "active_years": f"{min(years[a])}-{max(years[a])}",
            })
        r["top10"] = table
        tot_dc = sum(len(v) for v in dcommits.values())
        r["top5_design"] = [{"developer": disp(a), "design": design[a], "design_pct": pct(design[a], tot_d),
                             "design_commits": len(dcommits[a]), "design_commits_pct": pct(len(dcommits[a]), tot_dc),
                             "refactorings_pct": pct(inst[a], tot_i), "rank_by_refactorings": top.index(a) + 1}
                            for a in top_d[:5]]
        res[p] = r
        with open(f"{out}/{p}_contributors.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["rank", "developer", "commits", "refactoring_commits", "refactorings", "design_level",
                        "high", "medium", "low", "production"])
            for i, a in enumerate(top, 1):
                w.writerow([i, disp(a), commits_by[a], len(rcommits[a]), inst[a], design[a],
                            lv[(a, "high")], lv[(a, "medium")], lv[(a, "low")], prod[a]])
        curves[p] = {"Commits": lorenz([commits_by[a] for a in devs]),
                     "Refactorings": lorenz([inst[a] for a in devs]),
                     "Design-level refactorings": lorenz([design[a] for a in devs])}
    json.dump(res, open(f"{out}/contributors.json", "w"), indent=1)

    # Figure: cumulative share held by the most active x% of developers
    COL = {"Commits": "#8a8986", "Refactorings": "#2a78d6", "Design-level refactorings": "#eb6834"}
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.spines.top": False,
                         "axes.spines.right": False, "axes.edgecolor": "#52514e", "xtick.color": "#52514e",
                         "ytick.color": "#52514e", "axes.labelcolor": "#52514e"})
    fig, axes = plt.subplots(1, 3, figsize=(7.0, 2.9), sharey=True)
    for ax, p in zip(axes, P):
        for lab, (xs, ys) in curves[p].items():
            ax.plot(xs, ys, color=COL[lab], lw=2, label=lab)
        ax.plot([0, 100], [0, 100], color="#c9c8c4", lw=1, ls="--")
        ax.set_xlim(0, 20); ax.set_ylim(0, 100)
        ax.set_title(N[p], loc="left", fontsize=9.5, fontweight="bold", color="#0b0b0b")
        ax.grid(color="#e4e3df", lw=0.6); ax.set_axisbelow(True); ax.tick_params(length=0)
        ax.set_xticks([0, 5, 10, 15, 20]); ax.set_xticklabels(["0", "5%", "10%", "15%", "20%"])
    axes[0].set_ylabel("Share of the project's total (%)")
    axes[1].set_xlabel("Most active developers (share of all developers)")
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, loc="upper center", ncol=3, frameon=False, fontsize=8, bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    for ext in ("pdf", "png"):
        fig.savefig(f"{out}/fig_contributors_lorenz.{ext}", dpi=200)
    return res


if __name__ == "__main__":
    print(json.dumps(main(*sys.argv[1:4]), indent=1))
