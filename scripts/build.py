#!/usr/bin/env python3
"""Generate dist/ distribution formats from the skill source of truth.

Source: skills/countly-integration/ (SKILL.md + references/)
Outputs (all under dist/):
  llms-full.txt                       flattened single file for any LLM
  AGENTS.md                           for AGENTS.md-aware tools (Codex etc.)
  cursor/countly.mdc                  Cursor rules format
  copilot-instructions.md             GitHub Copilot custom instructions
  countly-integration.skill           packaged zip for Claude.ai upload

Run from the repo root: python3 scripts/build.py
"""

import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "skills" / "countly-integration"
DIST = ROOT / "dist"

EXCLUDE_FILES = {".DS_Store"}


def read_skill():
    """Return (frontmatter dict-ish description, body) of SKILL.md and reference files."""
    text = (SKILL_DIR / "SKILL.md").read_text()
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    frontmatter, body = m.group(1), m.group(2)
    dm = re.search(r"description:\s*>-\n((?:\s{2,}.*\n?)+)", frontmatter)
    description = " ".join(line.strip() for line in dm.group(1).splitlines()) if dm else ""
    refs = {p.name: p.read_text() for p in sorted((SKILL_DIR / "references").glob("*.md"))}
    return description, body, refs


def flatten(body, refs):
    """One self-contained markdown document; reference links become inline sections."""
    # Drop the skill-relative links paragraph style; keep content intact and
    # append the referenced files as top-level sections.
    doc = body
    for name in refs:
        doc = re.sub(r"\[references/" + re.escape(name) + r"\]\(references/" + re.escape(name) + r"\)",
                     f"the “{title_of(refs[name])}” section below", doc)
    parts = ["# Countly Integration Guide for LLMs & AI Agents\n", doc.strip(), "\n"]
    for name, text in refs.items():
        parts.append("\n---\n\n" + text.strip() + "\n")
    return "\n".join(parts)


def title_of(md_text):
    for line in md_text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return "reference"


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    print(f"wrote {path.relative_to(ROOT)} ({len(content.splitlines())} lines)")


def package_skill():
    out = DIST / "countly-integration.skill"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(SKILL_DIR.rglob("*")):
            if f.is_file() and f.name not in EXCLUDE_FILES:
                zf.write(f, f.relative_to(SKILL_DIR.parent))
    print(f"wrote {out.relative_to(ROOT)}")


def main():
    description, body, refs = read_skill()
    flat = flatten(body, refs)

    write(DIST / "llms-full.txt", flat)

    write(DIST / "AGENTS.md",
          "# Countly analytics integration\n\n"
          "When integrating Countly (adding analytics, events, sessions, user\n"
          "properties, views, crashes, or login/logout identity), follow the guide\n"
          "below. Design the data model before writing SDK calls.\n\n---\n\n" + flat)

    write(DIST / "cursor" / "countly.mdc",
          "---\n"
          f"description: {description}\n"
          "alwaysApply: false\n"
          "---\n\n" + flat)

    write(DIST / "copilot-instructions.md",
          "<!-- Countly integration instructions for AI coding agents.\n"
          "     Append to .github/copilot-instructions.md or reference from it. -->\n\n" + flat)

    package_skill()


if __name__ == "__main__":
    main()
