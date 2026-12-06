"""Docs and changelog analyzer: what Click documents and what changed recently.

Read-only. Produces data/intermediate/docs_analysis.json.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

VERSION_RE = re.compile(r"\b(\d+\.\d+(?:\.\d+)?(?:(?:a|b|rc)\d+|\.dev\d*)?)\b")
RELEASED_RE = re.compile(r"Released\s+(\d{4}-\d{2}-\d{2})", re.IGNORECASE)
ISSUE_RE = re.compile(r"#(\d+)")
PR_RE = re.compile(r"\{(?:pr|issue)\}`(\d+)`")
IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
AUTODOC_RE = re.compile(r"(?:\{auto\w+\}|\.\.\s+auto\w+::)\s*([\w.]+)")
ATX_RE = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
SETEXT_RE = re.compile(r"^(-{3,}|={3,})\s*$")
BULLET_RE = re.compile(r"^[-*]\s+(.*)$")
RECENT_WINDOW = 8  # number of newest releases treated as "recent"


def _identifiers(text: str) -> set[str]:
    """Identifier-like words found inside inline code spans."""
    found: set[str] = set()
    for span in INLINE_CODE_RE.findall(text):
        found.update(IDENT_RE.findall(span))
    return found


def parse_changelog(text: str) -> list[dict]:
    """Split a changelog into releases and entries (newest first, file order)."""
    lines = text.splitlines()
    releases: list[dict] = []
    current: dict | None = None
    entry: dict | None = None
    skip: set[int] = set()

    for i, raw in enumerate(lines):
        if i in skip:
            continue
        line = raw.rstrip()
        nxt = lines[i + 1].rstrip() if i + 1 < len(lines) else ""

        title = None
        atx = ATX_RE.match(line)
        if atx:
            title = atx.group(2)
        elif line.strip() and not BULLET_RE.match(line) and SETEXT_RE.match(nxt):
            title = line.strip()
            skip.add(i + 1)

        if title is not None and (VERSION_RE.search(title) or "unreleased" in title.lower()):
            match = VERSION_RE.search(title)
            current = {
                "title": title,
                "version": match.group(1) if match else None,
                "unreleased": "unreleased" in title.lower(),
                "released": None,
                "entries": [],
            }
            releases.append(current)
            entry = None
            continue

        if current is None:
            continue

        released = RELEASED_RE.search(line)
        if released and entry is None and current["released"] is None:
            current["released"] = released.group(1)
            continue

        bullet = BULLET_RE.match(line)
        if bullet:
            entry = {"text": bullet.group(1).strip()}
            current["entries"].append(entry)
            continue

        if entry is not None and line.strip():
            entry["text"] += " " + line.strip()

    return releases


def index_docs(repo: Path, doc_files: list[str], public_names: set[str]) -> list[dict]:
    """Title, headings and mentioned public API for every docs file."""
    docs = []
    for rel in doc_files:
        text = (repo / rel).read_text(encoding="utf-8", errors="replace")
        headings: list[dict] = []
        code_lines: list[str] = []
        identifiers: set[str] = set()
        in_fence = False
        for line in text.splitlines():
            # Autodoc directives name the documented object, e.g.
            # ```{autoclass} click.Context  or  .. autoclass:: click.Context
            directive = AUTODOC_RE.search(line)
            if directive:
                identifiers.update(directive.group(1).split("."))
            stripped = line.lstrip()
            if stripped.startswith("```") or stripped.startswith("~~~"):
                in_fence = not in_fence
                continue
            if in_fence:
                code_lines.append(line)
                continue
            atx = ATX_RE.match(line)
            if atx:
                headings.append({"level": len(atx.group(1)), "title": atx.group(2)})
            identifiers |= _identifiers(line)
        identifiers |= set(IDENT_RE.findall("\n".join(code_lines)))
        docs.append({
            "path": rel,
            "title": headings[0]["title"] if headings else Path(rel).stem,
            "headings": [h["title"] for h in headings][:40],
            "line_count": text.count("\n") + 1,
            "mentioned_api": sorted(identifiers & public_names),
        })
    return docs


def analyze_docs_and_changelog(
    repo_path: str, scan_results: dict, public_names: set[str] | None = None
) -> dict:
    """Index the changelog and docs, and cross-reference them with the public API."""
    repo = Path(repo_path).resolve()
    public = public_names or set()

    releases: list[dict] = []
    if scan_results.get("changelog"):
        text = (repo / scan_results["changelog"]).read_text(encoding="utf-8", errors="replace")
        releases = parse_changelog(text)

    for release in releases:
        for entry in release["entries"]:
            full = entry["text"]
            refs = ISSUE_RE.findall(full) + PR_RE.findall(full)
            entry["issue_refs"] = sorted(set(refs), key=int)
            ids = _identifiers(full)
            entry["identifiers"] = sorted(ids & public) if public else sorted(ids)
            entry["text"] = full[:600]

    docs = index_docs(repo, scan_results["doc_files"], public)

    api_in_docs: dict[str, list[str]] = {}
    for doc in docs:
        for name in doc["mentioned_api"]:
            api_in_docs.setdefault(name, []).append(doc["path"])

    api_in_changelog: dict[str, list[str]] = {}
    api_recent_churn: dict[str, int] = {}
    for index, release in enumerate(releases):
        label = release["version"] or release["title"]
        for entry in release["entries"]:
            for name in entry["identifiers"]:
                if name not in public:
                    continue
                versions = api_in_changelog.setdefault(name, [])
                if label not in versions:
                    versions.append(label)
                if index < RECENT_WINDOW:
                    api_recent_churn[name] = api_recent_churn.get(name, 0) + 1

    return {
        "schema_version": "1.0",
        "changelog_file": scan_results.get("changelog"),
        "recent_window_releases": RECENT_WINDOW,
        "releases": releases,
        "docs": docs,
        "api_in_docs": api_in_docs,
        "api_in_changelog": api_in_changelog,
        "api_recent_churn": dict(sorted(api_recent_churn.items(), key=lambda kv: -kv[1])),
        "api_without_recent_churn": sorted(public - set(api_recent_churn)),
        "undocumented_api": sorted(public - set(api_in_docs)),
    }


if __name__ == "__main__":
    from task_factory.analysis.repo_scanner import scan_repository

    target = sys.argv[1] if len(sys.argv) > 1 else "data/repository/click"
    scan = scan_repository(target)

    public = None
    source_json = Path("data/intermediate/source_analysis.json")
    if source_json.is_file():
        data = json.loads(source_json.read_text(encoding="utf-8"))
        public = {a["name"] for a in data["public_api"]}

    result = analyze_docs_and_changelog(target, scan, public)
    out_path = Path("data/intermediate/docs_analysis.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2), encoding="utf-8")

    releases = result["releases"]
    with_refs = sum(1 for r in releases for e in r["entries"] if e["issue_refs"])
    summary = {
        "changelog_file": result["changelog_file"],
        "releases_found": len(releases),
        "total_entries": sum(len(r["entries"]) for r in releases),
        "entries_with_issue_or_pr_refs": with_refs,
        "first_entry_refs": releases[0]["entries"][0]["issue_refs"] if releases and releases[0]["entries"] else [],
        "docs_files": len(result["docs"]),
        "public_names_documented": len(result["api_in_docs"]),
        "undocumented_api": result["undocumented_api"],
        "api_without_recent_churn_count": len(result["api_without_recent_churn"]),
        "api_without_recent_churn_sample": result["api_without_recent_churn"][:12],
        "top_recent_churn": list(result["api_recent_churn"].items())[:6],
        "written_to": str(out_path),
    }
    if not releases and scan.get("changelog"):
        head = (Path(target) / scan["changelog"]).read_text(encoding="utf-8").splitlines()[:20]
        summary["debug_changelog_head"] = head
    print(json.dumps(summary, indent=2))