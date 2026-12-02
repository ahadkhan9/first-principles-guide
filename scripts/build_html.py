#!/usr/bin/env python3
"""Compile a compact Markdown (.md) or HTML fragment (.frag.html) into a standalone editorial HTML file."""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import math
import re
import sys
from html import escape
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
ASSETS_DIR = SKILL_DIR / "assets"

sys.path.insert(0, str(SCRIPT_DIR))
from diagrams import render_diagram  # noqa: E402


def _esc(val: Any, attr: bool = False) -> str:
    """Escape HTML without converting apostrophes to &#x27;."""
    s = escape(str(val), quote=False)
    if attr:
        s = s.replace('"', "&quot;")
    return s


def slugify(text: str) -> str:
    s = re.sub(r"&amp;|&", "and", text.lower())
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "section"


def strip_quotes(val: str) -> str:
    val = val.strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
        return val[1:-1]
    return val


def strip_markdown_inline(text: str) -> str:
    """Remove inline Markdown punctuation for plain-text attributes like <meta description>."""
    s = re.sub(r"`([^`]+)`", r"\1", text)
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
    s = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"\1", s)
    return s


def parse_frontmatter(raw: str) -> tuple[dict[str, Any], str]:
    """Parse lightweight YAML frontmatter (scalars, [a, b] arrays, and - item lists)."""
    if not raw.startswith("---\n") and not raw.startswith("---\r\n"):
        return {}, raw
    lines = raw.splitlines()
    end_idx = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end_idx = i
            break
    if end_idx is None:
        return {}, raw

    meta: dict[str, Any] = {}
    cur_list_key: str | None = None
    for line in lines[1:end_idx]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        list_m = re.match(r"^\s*-\s+(.+?)\s*$", line)
        if list_m and cur_list_key is not None:
            meta[cur_list_key].append(strip_quotes(list_m.group(1)))
            continue
        kv_m = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", line)
        if not kv_m:
            continue
        key = kv_m.group(1).strip().lower()
        val = kv_m.group(2).strip()
        if val == "":
            meta[key] = []
            cur_list_key = key
        elif val.startswith("[") and val.endswith("]"):
            inner = val[1:-1].strip()
            meta[key] = [strip_quotes(x) for x in inner.split(",") if x.strip()] if inner else []
            cur_list_key = None
        else:
            meta[key] = strip_quotes(val)
            cur_list_key = None

    body = "\n".join(lines[end_idx + 1 :])
    return meta, body


def render_inline(text: str, allow_badges: bool = False) -> str:
    """Escape HTML and convert inline code, bold, italic, links, and optional table badges."""
    stash: list[str] = []

    def _stash(html_frag: str) -> str:
        tok = f"\x00STASH{len(stash)}\x00"
        stash.append(html_frag)
        return tok

    def _code_repl(m: re.Match[str]) -> str:
        return _stash(f"<code>{_esc(m.group(1))}</code>")

    text = re.sub(r"`([^`]+)`", _code_repl, text)

    def _link_repl(m: re.Match[str]) -> str:
        lbl = _esc(m.group(1))
        url = _esc(m.group(2), attr=True)
        return _stash(f'<a href="{url}">{lbl}</a>')

    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", _link_repl, text)

    if allow_badges:
        def _badge_repl(m: re.Match[str]) -> str:
            cls = m.group(1).lower()
            lbl = _esc(m.group(2).strip())
            return _stash(f'<span class="badge b-{cls}">{lbl}</span>')

        text = re.sub(r"\[(yes|no|mid|neu):([^\]]+)\]", _badge_repl, text)

    out = _esc(text)
    out = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", out)

    for idx, frag in enumerate(stash):
        out = out.replace(f"\x00STASH{idx}\x00", frag)
    return out


def format_title_html(title: str, title_em: str | None = None) -> str:
    if "*" in title:
        parts = re.split(r"\*([^*]+)\*", title)
        out = []
        for idx, part in enumerate(parts):
            out.append(f"<em>{_esc(part)}</em>" if idx % 2 == 1 else _esc(part))
        return "".join(out)
    if title_em:
        return f"{_esc(title)} <em>{_esc(title_em)}</em>"
    return _esc(title)


def _highlight_wire_line(line: str) -> str:
    """Syntax-highlight a raw HTTP or log/SQL wire line cleanly without external libs."""
    stripped = line.strip()
    if stripped in ("\\r\\n", "\\r\\n (blank line)", "(blank line)"):
        label = "\\r\\n (blank line)" if "\\r\\n" in stripped else stripped
        return f'<span class="hl-sep">{_esc(label)}</span>'

    m_res = re.match(r"^(HTTP/\S+)\s+(\d{3})(.*)$", line)
    if m_res:
        code = int(m_res.group(2))
        cls = "hl-ok" if code < 400 else "hl-err"
        return f'{_esc(m_res.group(1))} <span class="{cls}">{_esc(m_res.group(2) + m_res.group(3))}</span>'

    m_req = re.match(r"^(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\s+(.+)$", line)
    if m_req:
        return f'<span class="hl-verb">{_esc(m_req.group(1))}</span> {_esc(m_req.group(2))}'

    if not stripped.startswith("{") and not stripped.startswith("["):
        m_hdr = re.match(r"^([A-Za-z0-9-]+:)(\s*.*)$", line)
        if m_hdr:
            return f'<span class="hl-hdr">{_esc(m_hdr.group(1))}</span>{_esc(m_hdr.group(2))}'

    return _esc(line)


def render_wire_card(title: str, raw_lines: list[str]) -> str:
    joined_probe = (title or "") + "\n" + "\n".join(raw_lines)
    is_http = bool(re.search(r"(^HTTP/|\bHTTP/1\.\d|^(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\s+/)", joined_probe, re.M))

    rows_html: list[str] = []
    copy_lines: list[str] = []
    for raw in raw_lines:
        if " # " in raw:
            code_part, ann_part = raw.split(" # ", 1)
            code_clean = code_part.rstrip()
            ann_clean = ann_part.strip()
        elif raw.lstrip().startswith("# "):
            continue
        else:
            code_clean = raw.rstrip()
            ann_clean = ""

        stripped = code_clean.strip()
        if stripped == "":
            copy_lines.append("")
            if is_http:
                rows_html.append(
                    '    <div class="wire-row">\n'
                    '      <div class="wire-code"><span class="hl-sep">\\r\\n (blank line)</span></div>\n'
                    f'      <div class="wire-ann">{render_inline(ann_clean) if ann_clean else "Boundary between headers and body."}</div>\n'
                    '    </div>'
                )
            else:
                rows_html.append('    <div class="wire-gap"></div>')
            continue

        if stripped in ("\\r\\n", "\\r\\n (blank line)", "(blank line)"):
            copy_lines.append("")
        else:
            copy_lines.append(code_clean)

        hl = _highlight_wire_line(code_clean)
        ann_html = render_inline(ann_clean) if ann_clean else ""
        rows_html.append(
            f'    <div class="wire-row">\n'
            f'      <div class="wire-code">{hl}</div>\n'
            f'      <div class="wire-ann">{ann_html}</div>\n'
            f'    </div>'
        )

    copy_payload = _esc("\n".join(copy_lines), attr=True)
    card_title = _esc(title or "Annotated Snippet")
    return (
        f'<div class="code-card">\n'
        f'  <div class="code-head">\n'
        f'    <span class="code-title">{card_title}</span>\n'
        f'    <button class="copy-btn" type="button" data-copy="{copy_payload}">Copy</button>\n'
        f'  </div>\n'
        f'  <div class="wire-body">\n'
        + "\n".join(rows_html)
        + "\n  </div>\n</div>"
    )


def render_code_card(lang: str, title: str, code_lines: list[str]) -> str:
    raw = "\n".join(code_lines)
    label = title or (lang.upper() if lang else "Snippet")
    copy_payload = _esc(raw, attr=True)
    return (
        f'<div class="code-card">\n'
        f'  <div class="code-head">\n'
        f'    <span class="code-title">{_esc(label)}</span>\n'
        f'    <button class="copy-btn" type="button" data-copy="{copy_payload}">Copy</button>\n'
        f'  </div>\n'
        f'  <pre class="code-pre"><code>{_esc(raw)}</code></pre>\n'
        f'</div>'
    )


def render_table(lines: list[str]) -> str:
    def split_row(row: str) -> list[str]:
        s = row.strip()
        if s.startswith("|"):
            s = s[1:]
        if s.endswith("|"):
            s = s[:-1]
        return [c.strip() for c in s.split("|")]

    headers = split_row(lines[0])
    body_rows = [split_row(r) for r in lines[2:] if r.strip()]
    tbl_cls = ' class="wide"' if len(headers) >= 4 else ""
    ths = "".join(f"<th>{render_inline(h, allow_badges=True)}</th>" for h in headers)
    trs = []
    for row in body_rows:
        tds = "".join(f"<td>{render_inline(c, allow_badges=True)}</td>" for c in row)
        trs.append(f"      <tr>{tds}</tr>")
    return (
        f'<div class="table-wrap">\n  <table{tbl_cls}>\n'
        f'    <thead><tr>{ths}</tr></thead>\n'
        f'    <tbody>\n' + "\n".join(trs) + "\n    </tbody>\n"
        '  </table>\n</div>'
    )


def render_cards_block(lines: list[str]) -> str:
    cards: list[tuple[str, str, list[str]]] = []
    cur_kicker = ""
    cur_title = ""
    cur_body: list[str] = []

    def flush() -> None:
        if cur_title or cur_body:
            cards.append((cur_kicker, cur_title, list(cur_body)))

    for ln in lines:
        m = re.match(r"^###\s+(.+)$", ln.strip())
        if m:
            flush()
            raw_h = m.group(1).strip()
            if "|" in raw_h:
                k, t = raw_h.split("|", 1)
                cur_kicker, cur_title = k.strip(), t.strip()
            else:
                cur_kicker, cur_title = "", raw_h
            cur_body = []
        else:
            if ln.strip():
                cur_body.append(ln.strip())
    flush()

    out = ['<div class="constraints">']
    for k, t, b in cards:
        out.append('  <div class="c-card">')
        if k:
            out.append(f'    <div class="c-num">{_esc(k)}</div>')
        out.append(f'    <div class="c-name">{render_inline(t)}</div>')
        out.append(f'    <p>{render_inline(" ".join(b))}</p>')
        out.append('  </div>')
    out.append('</div>')
    return "\n".join(out)


def render_pairs_block(lines: list[str]) -> str:
    pairs: list[tuple[str, list[str]]] = []
    cur_head = ""
    cur_paras: list[str] = []
    buf: list[str] = []

    def flush_para() -> None:
        if buf:
            cur_paras.append(" ".join(buf))
            buf.clear()

    def flush_pair() -> None:
        flush_para()
        if cur_head or cur_paras:
            pairs.append((cur_head, list(cur_paras)))

    for ln in lines:
        m = re.match(r"^###\s+(.+)$", ln.strip())
        if m:
            flush_pair()
            cur_head = m.group(1).strip()
            cur_paras = []
        elif not ln.strip():
            flush_para()
        else:
            buf.append(ln.strip())
    flush_pair()

    out = ['<div class="pair-grid">']
    for head, paras in pairs:
        head_html = render_inline(head)
        head_html = re.sub(r"<strong>([\s\S]*?)</strong>", r"<span>\1</span>", head_html)
        out.append('  <div class="pair-card">')
        out.append(f'    <div class="pair-head">{head_html}</div>')
        for p in paras:
            out.append(f'    <p>{render_inline(p)}</p>')
        out.append('  </div>')
    out.append('</div>')
    return "\n".join(out)


def render_layers_block(lines: list[str]) -> str:
    items: list[tuple[str, str]] = []
    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        s = re.sub(r"^[-*]\s+", "", s)
        m = re.match(r"^\*\*([^*:]+):?\*\*:?\s*(.+)$", s)
        if m:
            items.append((m.group(1).strip(), m.group(2).strip()))
        elif "|" in s:
            name, desc = s.split("|", 1)
            items.append((name.strip(), desc.strip()))
        else:
            items.append(("Layer", s))

    out = ['<div class="layers">']
    for name, desc in items:
        out.append('  <div class="layer">')
        out.append(f'    <div class="layer-name">{render_inline(name)}</div>')
        out.append(f'    <div class="layer-role">{render_inline(desc)}</div>')
        out.append('  </div>')
    out.append('</div>')
    return "\n".join(out)


def render_note_block(variant: str, title: str, lines: list[str]) -> str:
    cls = "note"
    if variant in ("warn", "tip"):
        cls += f" {variant}"
    paras: list[str] = []
    buf: list[str] = []
    for ln in lines:
        if not ln.strip():
            if buf:
                paras.append(render_inline(" ".join(buf)))
                buf.clear()
        else:
            buf.append(ln.strip())
    if buf:
        paras.append(render_inline(" ".join(buf)))
    body_html = "\n  ".join(f"<p>{p}</p>" for p in paras) if len(paras) > 1 else (paras[0] if paras else "")
    title_html = f'\n  <div class="note-title">{_esc(title)}</div>' if title else ""
    return f'<div class="{cls}">{title_html}\n  {body_html}\n</div>'


def render_traces_block(lines: list[str]) -> str:
    """Render :::traces stacked cards: `- input | [yes:Badge] | explanation` or `### input | [yes:Badge]`."""
    traces: list[tuple[str, str, list[str]]] = []
    cur_in = ""
    cur_badge = ""
    cur_body: list[str] = []

    def flush() -> None:
        if cur_in or cur_body:
            traces.append((cur_in, cur_badge, list(cur_body)))

    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        m_h = re.match(r"^###\s+(.+)$", s)
        if m_h:
            flush()
            parts = [p.strip() for p in m_h.group(1).split("|", 1)]
            cur_in = parts[0].strip("`")
            cur_badge = parts[1] if len(parts) > 1 else ""
            cur_body = []
            continue
        m_li = re.match(r"^[-*]\s+(.+)$", s)
        if m_li and "|" in m_li.group(1):
            flush()
            parts = [p.strip() for p in m_li.group(1).split("|", 2)]
            cur_in = parts[0].strip("`")
            cur_badge = parts[1] if len(parts) > 1 else ""
            cur_body = [parts[2]] if len(parts) > 2 and parts[2] else []
            continue
        cur_body.append(s)
    flush()

    out = ['<div class="trace-list">']
    for inp, badge, body in traces:
        badge_html = render_inline(badge, allow_badges=True) if badge else ""
        out.append('  <div class="trace-card">')
        out.append('    <div class="trace-top">')
        out.append(f'      <div class="trace-input">{_esc(inp)}</div>')
        if badge_html:
            out.append(f'      <div>{badge_html}</div>')
        out.append('    </div>')
        if body:
            out.append(f'    <div class="trace-body">{render_inline(" ".join(body))}</div>')
        out.append('  </div>')
    out.append('</div>')
    return "\n".join(out)


def render_compare_block(lines: list[str]) -> str:
    """Render :::compare 2-column tinted cards: `### [tone] Heading` + paragraphs."""
    cards: list[tuple[str, str, list[str]]] = []
    cur_tone = ""
    cur_head = ""
    cur_paras: list[str] = []
    buf: list[str] = []

    def flush_p() -> None:
        if buf:
            cur_paras.append(" ".join(buf))
            buf.clear()

    def flush_card() -> None:
        flush_p()
        if cur_head or cur_paras:
            cards.append((cur_tone, cur_head, list(cur_paras)))

    for ln in lines:
        s = ln.strip()
        m = re.match(r"^###\s+(?:\[([a-zA-Z]+)\]\s*)?(.+)$", s)
        if m:
            flush_card()
            cur_tone = (m.group(1) or "").lower()
            cur_head = m.group(2).strip()
            cur_paras = []
        elif not s:
            flush_p()
        else:
            buf.append(s)
    flush_card()

    out = ['<div class="compare-grid">']
    for tone, head, paras in cards:
        tcls = f" tone-{tone}" if tone in ("rust", "olive", "clay", "sky") else ""
        out.append(f'  <div class="cmp-card{tcls}">')
        out.append(f'    <div class="cmp-head">{render_inline(head)}</div>')
        out.append('    <div class="cmp-body">')
        for p in paras:
            out.append(f'      <p>{render_inline(p)}</p>')
        out.append('    </div>')
        out.append('  </div>')
    out.append('</div>')
    return "\n".join(out)


def render_steps_block(lines: list[str]) -> str:
    """Render :::steps numbered walkthrough cards from `### Title` or `- **Title:** body`."""
    steps: list[tuple[str, list[str]]] = []
    cur_t = ""
    cur_b: list[str] = []

    def flush() -> None:
        if cur_t or cur_b:
            steps.append((cur_t, list(cur_b)))

    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        m_h = re.match(r"^###\s+(.+)$", s)
        if m_h:
            flush()
            cur_t = m_h.group(1).strip()
            cur_b = []
            continue
        m_li = re.match(r"^[-*]\s+\*\*([^*:]+):?\*\*:?\s*(.+)$", s)
        if m_li:
            flush()
            cur_t = m_li.group(1).strip()
            cur_b = [m_li.group(2).strip()]
            continue
        cur_b.append(s)
    flush()

    out = ['<div class="step-list">']
    for idx, (ttl, body) in enumerate(steps, 1):
        out.append('  <div class="step-card">')
        out.append(f'    <div class="step-num">{idx:02d}</div>')
        out.append('    <div>')
        out.append(f'      <div class="step-title">{render_inline(ttl)}</div>')
        if body:
            out.append(f'      <div class="step-body">{render_inline(" ".join(body))}</div>')
        out.append('    </div>')
        out.append('  </div>')
    out.append('</div>')
    return "\n".join(out)


def render_tldr_block(title: str, lines: list[str]) -> str:
    label = title or "Key Takeaway"
    body = " ".join(ln.strip() for ln in lines if ln.strip())
    return (
        '<div class="tldr">\n'
        f'  <div class="tldr-label">{_esc(label)}</div>\n'
        f'  <p>{render_inline(body)}</p>\n'
        '</div>'
    )


def compile_markdown(body: str) -> tuple[str, list[tuple[str, str, str]], int]:
    """Compile custom Markdown into sectioned HTML + TOC entries + diagram count."""
    lines = body.splitlines()
    n = len(lines)
    i = 0

    sections: list[dict[str, Any]] = []
    cur_sec: dict[str, Any] | None = None
    diag_count = 0
    seen_ids: set[str] = set()

    def ensure_section() -> dict[str, Any]:
        nonlocal cur_sec
        if cur_sec is None:
            cur_sec = {"id": "overview", "num": "01", "kicker": "", "title": "Overview", "blocks": []}
            sections.append(cur_sec)
        return cur_sec

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        if stripped.startswith("## ") and not stripped.startswith("###"):
            raw_h = stripped[3:].strip()
            custom_id = None
            id_m = re.search(r"\s*\{#([A-Za-z0-9_-]+)\}\s*$", raw_h)
            if id_m:
                custom_id = id_m.group(1)
                raw_h = raw_h[: id_m.start()].strip()

            kicker = ""
            title = raw_h
            if "|" in raw_h:
                k, t = raw_h.split("|", 1)
                kicker, title = k.strip(), t.strip()

            sec_num = f"{len(sections) + 1:02d}"
            if kicker and not re.match(r"^\d{2}\b", kicker):
                kicker = f"{sec_num} · {kicker}"

            sec_id = custom_id or slugify(title)
            while sec_id in seen_ids:
                sec_id += "-2"
            seen_ids.add(sec_id)

            cur_sec = {"id": sec_id, "num": sec_num, "kicker": kicker, "title": title, "blocks": []}
            sections.append(cur_sec)
            i += 1
            continue

        sec = ensure_section()

        if stripped.startswith("<figure") or stripped.startswith("<svg"):
            tag = "figure" if stripped.startswith("<figure") else "svg"
            buf = [line]
            if f"</{tag}>" not in line:
                i += 1
                while i < n:
                    buf.append(lines[i])
                    if f"</{tag}>" in lines[i]:
                        break
                    i += 1
            sec["blocks"].append("\n".join(buf))
            i += 1
            continue

        if stripped.startswith("```"):
            fence_info = stripped[3:].strip()
            parts = fence_info.split(None, 1)
            lang = parts[0].lower() if parts else ""
            title = parts[1].strip() if len(parts) > 1 else ""
            i += 1
            code_lines: list[str] = []
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1

            if lang == "diagram":
                diag_count += 1
                spec = json.loads("\n".join(code_lines))
                sec["blocks"].append(render_diagram(spec, diag_count))
            elif lang == "wire":
                sec["blocks"].append(render_wire_card(title, code_lines))
            else:
                sec["blocks"].append(render_code_card(lang, title, code_lines))
            continue

        if stripped.startswith(":::"):
            m_con = re.match(r"^:::\s*([a-zA-Z0-9_-]+)(?:\[([^\]]+)\])?(?:\s+(.*))?$", stripped)
            kind = m_con.group(1).lower() if m_con else "note"
            variant = (m_con.group(2) or "").lower() if m_con else ""
            title = (m_con.group(3) or "").strip() if m_con else ""
            i += 1
            inner: list[str] = []
            while i < n and lines[i].strip() != ":::":
                inner.append(lines[i])
                i += 1
            i += 1

            if kind == "cards":
                sec["blocks"].append(render_cards_block(inner))
            elif kind == "pairs":
                sec["blocks"].append(render_pairs_block(inner))
            elif kind == "layers":
                sec["blocks"].append(render_layers_block(inner))
            elif kind == "traces":
                sec["blocks"].append(render_traces_block(inner))
            elif kind == "compare":
                sec["blocks"].append(render_compare_block(inner))
            elif kind == "steps":
                sec["blocks"].append(render_steps_block(inner))
            elif kind == "tldr":
                sec["blocks"].append(render_tldr_block(title, inner))
            else:
                sec["blocks"].append(render_note_block(variant, title, inner))
            continue

        if stripped.startswith("### "):
            sec["blocks"].append(f"<h3>{render_inline(stripped[4:].strip())}</h3>")
            i += 1
            continue

        if stripped.startswith("|") and i + 1 < n and re.match(r"^\|?[\s:|-]+\|", lines[i + 1].strip()):
            tbl_lines = [lines[i], lines[i + 1]]
            i += 2
            while i < n and lines[i].strip().startswith("|"):
                tbl_lines.append(lines[i])
                i += 1
            sec["blocks"].append(render_table(tbl_lines))
            continue

        if re.match(r"^[-*]\s+", stripped):
            items: list[str] = []
            while i < n and re.match(r"^\s*[-*]\s+", lines[i]):
                item_txt = re.sub(r"^\s*[-*]\s+", "", lines[i]).strip()
                items.append(f"  <li>{render_inline(item_txt)}</li>")
                i += 1
            sec["blocks"].append('<ul class="clean">\n' + "\n".join(items) + "\n</ul>")
            continue

        if re.match(r"^\d+\.\s+", stripped):
            items = []
            while i < n and re.match(r"^\s*\d+\.\s+", lines[i]):
                item_txt = re.sub(r"^\s*\d+\.\s+", "", lines[i]).strip()
                items.append(f"  <li>{render_inline(item_txt)}</li>")
                i += 1
            sec["blocks"].append('<ol class="clean">\n' + "\n".join(items) + "\n</ol>")
            continue

        para_lines = [stripped]
        i += 1
        while i < n:
            nxt = lines[i].strip()
            if (
                not nxt
                or nxt.startswith("#")
                or nxt.startswith("```")
                or nxt.startswith(":::")
                or nxt.startswith("<figure")
                or nxt.startswith("<svg")
                or re.match(r"^[-*]\s+", nxt)
                or re.match(r"^\d+\.\s+", nxt)
                or (nxt.startswith("|") and i + 1 < n and "|" in lines[i + 1])
            ):
                break
            para_lines.append(nxt)
            i += 1
        sec["blocks"].append(f"<p>{render_inline(' '.join(para_lines))}</p>")

    sec_html: list[str] = []
    toc_entries: list[tuple[str, str, str]] = []
    for sec in sections:
        toc_entries.append((sec["id"], sec["num"], sec["title"]))
        kicker_html = f'      <div class="sec-kicker">{_esc(sec["kicker"])}</div>\n' if sec["kicker"] else ""
        inner_html = "\n\n".join("      " + b.replace("\n", "\n      ") for b in sec["blocks"])
        sec_html.append(
            f'    <section id="{_esc(sec["id"], attr=True)}">\n'
            f'{kicker_html}'
            f'      <h2>{render_inline(sec["title"])}</h2>\n\n'
            f'{inner_html}\n'
            f'    </section>'
        )

    return "\n\n".join(sec_html), toc_entries, diag_count


def compile_fragment(body: str) -> tuple[str, list[tuple[str, str, str]], int]:
    """Compile an HTML fragment (.frag.html), expanding <!-- @diagram {...} --> blocks."""
    diag_count = 0

    def _diag_repl(m: re.Match[str]) -> str:
        nonlocal diag_count
        diag_count += 1
        spec = json.loads(m.group(1))
        return render_diagram(spec, diag_count)

    body = re.sub(r"<!--\s*@diagram\s*([\s\S]*?)-->", _diag_repl, body)
    toc_entries: list[tuple[str, str, str]] = []
    for idx, m in enumerate(re.finditer(r'<section\s+[^>]*id=["\']([^"\']+)["\'][^>]*>[\s\S]*?<h2[^>]*>([\s\S]*?)</h2>', body, re.I), 1):
        clean_title = re.sub(r"<[^>]+>", "", m.group(2)).strip()
        toc_entries.append((m.group(1), f"{idx:02d}", clean_title))
    return body.strip(), toc_entries, diag_count


def build_docs_meta(meta: dict[str, Any], clean_title: str) -> str:
    lines = [
        "<!-- docs-meta",
        f"title: {clean_title}",
        f"date: {meta.get('date') or _dt.date.today().isoformat()}",
        f"kind: {meta.get('kind') or 'guide'}",
    ]
    themes = meta.get("themes") or []
    if themes:
        lines.append(f"themes: [{', '.join(themes)}]")
    topics = meta.get("topics") or []
    if topics:
        lines.append(f"topics: [{', '.join(topics)}]")
    lines.append("-->")
    return "\n".join(lines)


def _count_rendered_words(html_frag: str) -> int:
    txt = re.sub(r"<svg[\s\S]*?</svg>", " ", html_frag, flags=re.I)
    txt = re.sub(r"<script[\s\S]*?</script>", " ", txt, flags=re.I)
    txt = re.sub(r"<style[\s\S]*?</style>", " ", txt, flags=re.I)
    txt = re.sub(r"<[^>]+>", " ", txt)
    txt = re.sub(r"&[a-zA-Z0-9#]+;", " ", txt)
    return len(re.findall(r"\S+", txt))


def build_document(src_path: Path, out_path: Path) -> dict[str, Any]:
    raw = src_path.read_text(encoding="utf-8")
    meta, body = parse_frontmatter(raw)

    is_frag = src_path.name.endswith(".frag.html") or src_path.suffix.lower() == ".html"
    if is_frag:
        main_html, toc_entries, diag_count = compile_fragment(body)
    else:
        main_html, toc_entries, diag_count = compile_markdown(body)

    raw_title = str(meta.get("title") or (toc_entries[0][2] if toc_entries else src_path.stem))
    clean_title = re.sub(r"\*([^*]+)\*", r"\1", raw_title)
    title_html = format_title_html(raw_title, meta.get("title_em"))
    raw_desc = str(meta.get("description") or meta.get("lede") or clean_title)
    # Typographic apostrophe avoids both &#x27; entities and [^"']* attribute regex truncation
    description = strip_markdown_inline(raw_desc).replace("'", "\u2019")
    eyebrow = str(meta.get("eyebrow") or "First-Principles Guide")
    lede = str(meta.get("lede") or "")
    date_str = str(meta.get("date") or _dt.date.today().isoformat())

    toc_html = "\n".join(
        f'      <li><a href="#{_esc(sid, attr=True)}"><span class="num">{_esc(num)}</span><span>{_esc(ttl)}</span></a></li>'
        for sid, num, ttl in toc_entries
    )

    cheat = meta.get("cheat_sheet") or []
    if cheat:
        cheat_payload = json.dumps(cheat, ensure_ascii=False).replace("</", "<\\/")
        cheat_script = f'<script type="application/json" id="cheat-sheet-data">{cheat_payload}</script>'
        copy_btn = '<button class="copy-btn" id="copyNotesBtn" type="button">Copy Mental-Model Cheat Sheet</button>'
    else:
        cheat_script = ""
        copy_btn = ""

    footer_html = (
        '    <footer class="endnote">\n'
        '      <span>Self-contained editorial guide &#183; zero external dependencies</span>\n'
        f'      {copy_btn}\n'
        '    </footer>'
    )

    # First pass header with placeholder read_time to compute exact <main> word count
    def make_header(rt: str) -> str:
        return (
            '    <header>\n'
            f'      <div class="eyebrow">{_esc(eyebrow)}</div>\n'
            f'      <h1>{title_html}</h1>\n'
            + (f'      <p class="lede">{render_inline(lede)}</p>\n' if lede else "")
            + '      <div class="meta">\n'
            f'        <span>{_esc(rt)}</span>\n'
            '        <span>&#183;</span>\n'
            f'        <span>{len(toc_entries)} sections &#183; {diag_count} diagrams</span>\n'
            '        <span>&#183;</span>\n'
            f'        <span>{_esc(date_str)}</span>\n'
            '      </div>\n'
            '    </header>'
        )

    words = _count_rendered_words(make_header("~10 min read") + "\n" + main_html + "\n" + footer_html)
    read_time = str(meta.get("read_time") or f"~{max(3, math.ceil(words / 210))} min read")
    header_html = make_header(read_time)

    shell = (ASSETS_DIR / "shell.html").read_text(encoding="utf-8")
    css = (ASSETS_DIR / "editorial.css").read_text(encoding="utf-8")
    js = (ASSETS_DIR / "editorial.js").read_text(encoding="utf-8")

    replacements = {
        "<!-- @docs-meta -->": build_docs_meta(meta, clean_title),
        "<!-- @title -->": _esc(clean_title),
        "<!-- @description -->": _esc(description, attr=True),
        "<!-- @style -->": css.strip(),
        "<!-- @extra-css -->": "",
        "<!-- @toc-items -->": toc_html,
        "<!-- @header -->": header_html,
        "<!-- @main -->": main_html,
        "<!-- @footer -->": footer_html,
        "<!-- @cheat-sheet-script -->": cheat_script,
        "<!-- @script -->": js.strip(),
        "<!-- @extra-js -->": "",
    }
    html_out = shell
    for marker, val in replacements.items():
        html_out = html_out.replace(marker, val, 1)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html_out, encoding="utf-8")

    src_bytes = len(raw.encode("utf-8"))
    out_bytes = len(html_out.encode("utf-8"))
    savings_pct = round((1 - src_bytes / out_bytes) * 100, 1) if out_bytes else 0.0

    return {
        "source": str(src_path),
        "output": str(out_path),
        "source_kb": round(src_bytes / 1024, 1),
        "output_kb": round(out_bytes / 1024, 1),
        "savings_pct": savings_pct,
        "words": words,
        "sections": len(toc_entries),
        "diagrams": diag_count,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Build standalone editorial HTML from Markdown or HTML fragment.")
    ap.add_argument("input", help="Path to source .md or .frag.html file")
    ap.add_argument("--out", required=True, help="Destination standalone .html file")
    ap.add_argument("--no-audit", action="store_true", help="Skip running audit_html.py")
    ap.add_argument("--editorial", action="store_true", help="Run editorial checks during audit")
    ap.add_argument("--no-emulators", action="store_true", help="Fail if interactive emulator widgets appear")
    ap.add_argument("--min-words", type=int, default=1500)
    ap.add_argument("--max-words", type=int, default=2400)
    args = ap.parse_args()

    src_path = Path(args.input).resolve()
    out_path = Path(args.out).resolve()
    stats = build_document(src_path, out_path)
    print(
        f"Built {out_path.name}: {stats['source_kb']} KB src -> {stats['output_kb']} KB html "
        f"({stats['savings_pct']}% boilerplate eliminated) · {stats['words']} words · "
        f"{stats['sections']} sections · {stats['diagrams']} diagrams"
    )

    if not args.no_audit:
        from audit_html import audit_file  # noqa: E402

        ok, report = audit_file(
            out_path,
            editorial=args.editorial,
            no_emulators=args.no_emulators,
            min_words=args.min_words,
            max_words=args.max_words,
        )
        print(report)
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
