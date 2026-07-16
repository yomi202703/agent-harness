#!/usr/bin/env python3
"""regenerate index.md for a superdeepresearch vault from frontmatter (topic-agnostic).
Groups source pages by primary family; lists concepts/methods/ideas/donors/queries nodes.
Usage: gen_index.py --vault PATH [--skip-family FAM,...]
--skip-family: umbrella families shared by (nearly) every source; skipped when
picking a source's primary family so grouping stays informative.
"""
import os, re, glob, argparse

def frontmatter(path):
    t = open(path, encoding="utf-8").read()
    m = re.search(r"^---\n(.*?)\n---", t, re.S)
    d = {}
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                d[k.strip()] = v.strip()
    return d

def fam_list(fm):
    return [x.strip() for x in fm.get("family", "").strip("[]").split(",") if x.strip()]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vault", required=True)
    ap.add_argument("--skip-family", default="",
                    help="comma-separated umbrella families to skip when picking a source's primary family")
    a = ap.parse_args()
    skip = {x.strip() for x in a.skip_family.split(",") if x.strip()}
    os.chdir(a.vault)
    lines = ["---", "type: index", "title: index", "tags: [index]", "---", "", "# index", ""]

    for d in ("concepts", "ideas", "donors", "methods"):
        fs = sorted(glob.glob(f"{d}/*.md"))
        if not fs:
            continue
        lines.append(f"## {d} ({len(fs)})")
        for f in fs:
            slug = os.path.basename(f)[:-3]
            fm = frontmatter(f)
            lines.append(f"- [[{d}/{slug}]] - {fm.get('title', slug)}")
        lines.append("")

    srcs = sorted(glob.glob("sources/*.md"))
    if srcs:
        by = {}
        for f in srcs:
            fm = frontmatter(f); sid = os.path.basename(f)[:-3]
            fams = fam_list(fm)
            primary = next((c for c in fams if c not in skip), fams[0] if fams else "unsorted")
            by.setdefault(primary, []).append((sid, fm.get("title", sid), fm.get("verdict", "")))
        lines.append(f"## sources ({len(srcs)}, by family)")
        for fam in sorted(by):
            lines.append(f"### {fam} ({len(by[fam])})")
            for sid, title, verdict in sorted(by[fam]):
                v = f" `{verdict}`" if verdict else ""
                lines.append(f"- [[sources/{sid}]]{v} - {title}")
            lines.append("")

    qs = sorted(glob.glob("queries/*.md"))
    if qs:
        lines.append(f"## queries ({len(qs)})")
        for f in qs:
            slug = os.path.basename(f)[:-3]
            lines.append(f"- [[queries/{slug}]]")
        lines.append("")

    open("index.md", "w", encoding="utf-8").write("\n".join(lines))
    print("index.md regenerated:", len(srcs), "sources")

if __name__ == "__main__":
    main()
