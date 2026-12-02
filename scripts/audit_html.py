#!/usr/bin/env python3
"""Zero-token mechanical verification gate for standalone editorial HTML guides."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from typing import Any

BANNED_PROSE_WORDS = [
    "simply",
    "obviously",
    "basically",
    "just",
    "magic",
    "seamless",
    "unlock",
    "game-changing",
    "in today's fast-paced",
    "in today’s fast-paced",
    "delve",
    "tapestry",
    "waiter",
    "restaurant menu",
]

PLACEHOLDER_RE = re.compile(
    r"<!--\s*@|\{\{[^}]+\}\}|lorem ipsum|dolor sit amet|\bTODO\b|\bTBD\b",
    re.I,
)


def _strip_code_and_assets(html: str) -> str:
    s = re.sub(r"<script[\s\S]*?</script>", " ", html, flags=re.I)
    s = re.sub(r"<style[\s\S]*?</style>", " ", s, flags=re.I)
    s = re.sub(r"<svg[\s\S]*?</svg>", " ", s, flags=re.I)
    s = re.sub(r"<pre[\s\S]*?</pre>", " ", s, flags=re.I)
    s = re.sub(r"<code[\s\S]*?</code>", " ", s, flags=re.I)
    return s


def audit_html(
    html: str,
    *,
    editorial: bool = False,
    no_emulators: bool = False,
    min_words: int = 1500,
    max_words: int = 2400,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []

    # Strip <pre><code> so examples in documentation prose don't trigger asset/HTML rules
    html_no_pre = re.sub(r"<pre[\s\S]*?</pre>", " ", html, flags=re.I)
    html_no_pre = re.sub(r"<code[\s\S]*?</code>", " ", html_no_pre, flags=re.I)

    # 1. External dependencies
    if re.search(r"<script\b[^>]*\bsrc=", html_no_pre, re.I):
        errors.append("external <script src=...> found")
    if re.search(r"<link\b[^>]*\bhref=", html_no_pre, re.I):
        errors.append("external <link href=...> found")
    for m in re.finditer(r"<style[^>]*>([\s\S]*?)</style>", html, re.I):
        if re.search(r"@import\b|fonts\.googleapis|cdn\.", m.group(1), re.I):
            errors.append("external CSS @import or CDN reference found in <style>")
    if re.search(r"fonts\.googleapis|cdn\.", html_no_pre, re.I):
        errors.append("external CDN or Google Fonts URL reference found")

    # 2. Inline JS syntax + DOM IDs
    js_blocks: list[str] = []
    for m in re.finditer(r"<script([^>]*)>([\s\S]*?)</script>", html, re.I):
        attrs = m.group(1) or ""
        if re.search(r'type\s*=\s*["\']application/json["\']', attrs, re.I):
            continue
        js_blocks.append(m.group(2))

    all_ids = set(re.findall(r'\bid\s*=\s*["\']([^"\']+)["\']', html_no_pre))
    for js in js_blocks:
        for id_m in re.finditer(r'getElementById\(\s*["\']([^"\']+)["\']\s*\)', js):
            target = id_m.group(1)
            if target not in all_ids:
                errors.append(f"JS getElementById('{target}') target missing from DOM")

    node_bin = shutil.which("node")
    if node_bin and js_blocks:
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as tf:
            tf.write("\n;\n".join(js_blocks))
            tmp_js = Path(tf.name)
        try:
            proc = subprocess.run([node_bin, "--check", str(tmp_js)], capture_output=True, text=True)
            if proc.returncode != 0:
                errors.append(f"JS syntax error: {(proc.stderr or proc.stdout).strip()}")
        finally:
            tmp_js.unlink(missing_ok=True)

    # 3. Duplicate IDs (catches colliding SVG marker IDs too)
    id_counts = Counter(re.findall(r'\bid\s*=\s*["\']([^"\']+)["\']', html_no_pre))
    dupes = [k for k, v in id_counts.items() if v > 1]
    if dupes:
        errors.append(f"duplicate HTML/SVG element IDs: {', '.join(dupes)}")

    # 4. SVG accessibility, XML well-formedness, viewBox + enclosing <rect> padding check
    svgs = list(re.finditer(r"<svg\b([^>]*)>([\s\S]*?)</svg>", html_no_pre, re.I))
    for idx, m in enumerate(svgs, 1):
        attrs = m.group(1) or ""
        vb_m = re.search(r'\bviewBox\s*=\s*["\']\s*([-\d.]+)\s+([-\d.]+)\s+([\d.]+)\s+([\d.]+)\s*["\']', attrs, re.I)
        if not vb_m:
            errors.append(f"SVG #{idx} missing valid viewBox")
        if not re.search(r'\brole\s*=\s*["\']img["\']', attrs, re.I):
            errors.append(f"SVG #{idx} missing role=\"img\"")
        if not re.search(r"\baria-label\s*=", attrs, re.I):
            errors.append(f"SVG #{idx} missing aria-label")
        try:
            root = ET.fromstring(m.group(0))
            if vb_m:
                vx, vy, vw, vh = (float(vb_m.group(i)) for i in range(1, 5))
                rects: list[tuple[float, float, float, float]] = []
                for rel in root.iter():
                    if rel.tag.endswith("rect"):
                        try:
                            rx = float(rel.attrib.get("x", "0"))
                            ry = float(rel.attrib.get("y", "0"))
                            rw = float(rel.attrib.get("width", "0"))
                            rh = float(rel.attrib.get("height", "0"))
                            op = float(rel.attrib.get("opacity", "1"))
                        except ValueError:
                            continue
                        # Skip backdrop highlight masks / thin divider bars
                        if op < 1.0 or rh <= 18.0 or rw <= 0:
                            continue
                        rects.append((rx, ry, rw, rh))

                for el in root.iter():
                    if el.tag.endswith("text"):
                        txt = "".join(el.itertext()).strip()
                        if not txt:
                            continue
                        try:
                            tx = float(el.attrib.get("x", "0"))
                            ty = float(el.attrib.get("y", "0"))
                            fs = float(el.attrib.get("font-size", "12"))
                        except ValueError:
                            continue
                        anchor = el.attrib.get("text-anchor", "start").lower()
                        is_mono = "mono" in el.attrib.get("font-family", "").lower()
                        est_w = len(txt) * fs * (0.62 if is_mono else 0.54)
                        if anchor == "middle":
                            x0, x1 = tx - est_w / 2, tx + est_w / 2
                        elif anchor == "end":
                            x0, x1 = tx - est_w, tx
                        else:
                            x0, x1 = tx, tx + est_w
                        if x0 < vx - 6 or x1 > vx + vw + 6 or ty > vy + vh + 4:
                            errors.append(
                                f"SVG #{idx} text overflow outside viewBox ({vx:.0f}..{vx+vw:.0f}): '{txt[:32]}' [{x0:.1f}..{x1:.1f}]"
                            )
                        cx = (x0 + x1) / 2
                        cy = ty - fs * 0.35
                        enclosing = [r for r in rects if r[0] <= cx <= r[0] + r[2] and r[1] <= cy <= r[1] + r[3]]
                        if enclosing:
                            rx, ry, rw, rh = min(enclosing, key=lambda r: r[2] * r[3])
                            if x0 < rx + 3.5 or x1 > rx + rw - 3.5:
                                errors.append(
                                    f"SVG #{idx} text overflows rect ({rx:.0f}..{rx+rw:.0f}): '{txt[:32]}' [{x0:.1f}..{x1:.1f}]"
                                )
        except ET.ParseError as exc:
            errors.append(f"SVG #{idx} invalid XML: {exc}")

    # 4b. Indexer-safe HTML checks (description apostrophes, &amp; in h2, wire CSS, wide tables)
    meta_desc = re.search(r'<meta\s+name=["\']description["\']\s+content="([^"]*)"', html, re.I)
    if meta_desc and "'" in meta_desc.group(1):
        errors.append("meta description contains straight apostrophe (use ’ for safe HTML/indexer parsing)")
    for h2_m in re.finditer(r"<h2[^>]*>([\s\S]*?)</h2>", html_no_pre, re.I):
        if "&amp;" in h2_m.group(1):
            errors.append(f"<h2> contains '&amp;' ('{h2_m.group(1).strip()}' — use 'and' for clean heading extraction)")

    style_m = re.search(r"<style[^>]*>([\s\S]*?)</style>", html, re.I)
    if style_m and ".wire-code" in html_no_pre:
        wire_css = style_m.group(1)
        if "pre-wrap" not in wire_css or "overflow-wrap" not in wire_css:
            errors.append(".wire-code CSS missing white-space: pre-wrap / overflow-wrap (risks bleed on long lines)")

    for tw_m in re.finditer(r'<div[^>]*class=["\'][^"\']*table-wrap[^"\']*["\'][^>]*>\s*<table([^>]*)>([\s\S]*?)</table>', html_no_pre, re.I):
        t_attrs, t_body = tw_m.group(1), tw_m.group(2)
        col_count = len(re.findall(r"<th\b", t_body, re.I))
        if col_count >= 4 and not re.search(r'\bclass\s*=\s*["\'][^"\']*\bwide\b', t_attrs, re.I):
            errors.append(f"{col_count}-column table inside .table-wrap missing class=\"wide\" (min-width: 600px)")

    # 5. TOC target integrity
    toc_m = re.search(r'<aside[^>]*class=["\'][^"\']*\btoc\b[^"\']*["\'][^>]*>([\s\S]*?)</aside>', html, re.I)
    if toc_m:
        for href_m in re.finditer(r'href\s*=\s*["\']#([^"\']+)["\']', toc_m.group(1)):
            target = href_m.group(1)
            if target not in all_ids:
                errors.append(f"TOC link '#{target}' has no matching section id")

    # 6. Stray escapes & unresolved placeholders
    prose_raw = _strip_code_and_assets(html)
    # Remove remaining non-docs-meta HTML comments before placeholder scan
    prose_no_comments = re.sub(r"<!--(?!\s*@)[\s\S]*?-->", " ", prose_raw)
    visible_text = re.sub(r"<[^>]+>", " ", prose_no_comments)

    if "\\$" in visible_text:
        errors.append("stray escaped '\\$' found in visible prose (use plain '$' in HTML)")
    ph = PLACEHOLDER_RE.search(html_no_pre)
    if ph:
        errors.append(f"unresolved placeholder or TODO found: '{ph.group(0)}'")

    # 7. Word count on <main>
    main_m = re.search(r"<main[^>]*>([\s\S]*?)</main>", html, re.I)
    main_html = main_m.group(1) if main_m else html
    main_text = re.sub(r"<svg[\s\S]*?</svg>", " ", main_html, flags=re.I)
    main_text = re.sub(r"<script[\s\S]*?</script>", " ", main_text, flags=re.I)
    main_text = re.sub(r"<style[\s\S]*?</style>", " ", main_text, flags=re.I)
    main_text = re.sub(r"<[^>]+>", " ", main_text)
    main_text = re.sub(r"&[a-zA-Z0-9#]+;", " ", main_text)
    word_count = len(re.findall(r"\S+", main_text))

    # 8. Editorial checks
    banned_hits: list[str] = []
    if editorial:
        if word_count < min_words or word_count > max_words:
            errors.append(f"editorial word count {word_count} outside [{min_words}, {max_words}]")
        for term in BANNED_PROSE_WORDS:
            pat = re.compile(r"\b" + re.escape(term) + r"\b", re.I)
            if pat.search(visible_text):
                banned_hits.append(term)
        if banned_hits:
            errors.append(f"banned prose intensifiers/cliches found: {', '.join(banned_hits)}")

    # 9. No-emulator check
    if no_emulators:
        if re.search(r'<input\b[^>]*type\s*=\s*["\']range["\']', html_no_pre, re.I):
            errors.append("interactive range slider found under --no-emulators")
        if re.search(r"<canvas\b", html_no_pre, re.I):
            errors.append("<canvas> widget found under --no-emulators")
        if re.search(r"\b(quiz-card|score-banner|sim-panel)\b", html_no_pre, re.I):
            errors.append("quiz/simulator widget class found under --no-emulators")

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "stats": {
            "words": word_count,
            "svgs": len(svgs),
            "bytes": len(html.encode("utf-8")),
        },
    }


def audit_file(
    path: Path,
    *,
    editorial: bool = False,
    no_emulators: bool = False,
    min_words: int = 1500,
    max_words: int = 2400,
) -> tuple[bool, str]:
    html = path.read_text(encoding="utf-8")
    res = audit_html(
        html,
        editorial=editorial,
        no_emulators=no_emulators,
        min_words=min_words,
        max_words=max_words,
    )
    s = res["stats"]
    if res["ok"]:
        msg = f"Audit PASS ({path.name}): {s['words']} words · {s['svgs']} SVGs · {round(s['bytes']/1024, 1)} KB · 0 errors"
    else:
        lines = [f"Audit FAIL ({path.name}): {len(res['errors'])} error(s)"]
        for err in res["errors"]:
            lines.append(f"  - {err}")
        msg = "\n".join(lines)
    return res["ok"], msg


def main() -> int:
    ap = argparse.ArgumentParser(description="Mechanical audit for standalone editorial HTML guides.")
    ap.add_argument("file", help="Path to standalone .html file")
    ap.add_argument("--editorial", action="store_true", help="Enforce word bounds & zero banned intensifiers")
    ap.add_argument("--no-emulators", action="store_true", help="Reject range sliders, canvases, quizzes")
    ap.add_argument("--min-words", type=int, default=1500)
    ap.add_argument("--max-words", type=int, default=2400)
    ap.add_argument("--json", action="store_true", help="Print JSON output")
    args = ap.parse_args()

    p = Path(args.file).resolve()
    if args.json:
        res = audit_html(
            p.read_text(encoding="utf-8"),
            editorial=args.editorial,
            no_emulators=args.no_emulators,
            min_words=args.min_words,
            max_words=args.max_words,
        )
        print(json.dumps(res, indent=2))
        return 0 if res["ok"] else 1

    ok, msg = audit_file(
        p,
        editorial=args.editorial,
        no_emulators=args.no_emulators,
        min_words=args.min_words,
        max_words=args.max_words,
    )
    print(msg)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
