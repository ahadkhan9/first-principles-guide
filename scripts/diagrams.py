#!/usr/bin/env python3
"""Pure-Python static SVG diagram generators (Julia Evans style) for first-principles guides."""
from __future__ import annotations

import textwrap
from html import escape
from typing import Any

TONES: dict[str, dict[str, str]] = {
    "neutral": {"fill": "var(--paper)", "stroke": "var(--g300)", "text": "var(--slate)", "sub": "var(--g500)", "line": "var(--slate)"},
    "muted":   {"fill": "var(--g50)",   "stroke": "var(--g300)", "text": "var(--slate)", "sub": "var(--g500)", "line": "var(--g500)"},
    "oat":     {"fill": "var(--g100)",  "stroke": "var(--g300)", "text": "var(--slate)", "sub": "var(--g700)", "line": "var(--slate)"},
    "clay":    {"fill": "var(--clay-bg)","stroke": "var(--clay)", "text": "var(--clay)",  "sub": "var(--g700)", "line": "var(--clay)"},
    "olive":   {"fill": "var(--olive-bg)","stroke":"var(--olive)","text": "var(--olive-tx)","sub": "var(--olive-tx)","line": "var(--olive)"},
    "rust":    {"fill": "var(--rust-bg)", "stroke": "var(--rust)","text": "var(--rust-tx)", "sub": "var(--rust-tx)", "line": "var(--rust)"},
    "sky":     {"fill": "var(--sky-bg)",  "stroke": "var(--sky)", "text": "var(--slate)",   "sub": "var(--g700)",    "line": "var(--sky)"},
    "amber":   {"fill": "var(--amber-bg)","stroke": "var(--amber-tx)","text":"var(--amber-tx)","sub":"var(--amber-tx)","line":"var(--amber-tx)"},
}


def _esc(val: Any, attr: bool = False) -> str:
    s = escape(str(val), quote=False)
    if attr:
        s = s.replace('"', "&quot;")
    return s


def _tone(name: str | None, default: str = "neutral") -> dict[str, str]:
    key = (name or default).strip().lower()
    if key == "slate":
        return TONES["neutral"]
    return TONES.get(key, TONES[default])


def _est_px(text: str, fs: float, is_mono: bool = False) -> float:
    return len(text) * fs * (0.63 if is_mono else 0.56)


def _fit_text(
    text: str,
    max_px: float,
    base_fs: float,
    *,
    is_mono: bool = False,
    max_lines: int = 2,
    min_fs: float = 8.5,
) -> tuple[list[str], float]:
    """Fit text inside max_px by wrapping cleanly and scaling font size only when needed."""
    text = str(text or "").strip()
    if not text:
        return ([""], base_fs)

    factor = 0.63 if is_mono else 0.56
    if max_lines == 1:
        fs = base_fs
        while fs > min_fs and _est_px(text, fs, is_mono) > max_px:
            fs = round(fs - 0.5, 1)
        if _est_px(text, fs, is_mono) > max_px:
            max_chars = max(4, int(max_px / (fs * factor)))
            if len(text) > max_chars:
                text = text[: max(1, max_chars - 1)].rstrip() + "…"
        return ([text], fs)

    # Try wrapping at base_fs, then slightly smaller font if needed
    fs = base_fs
    while fs >= min_fs:
        max_chars = max(6, int(max_px / (fs * factor)))
        lines = textwrap.wrap(text, width=max_chars, break_long_words=False, break_on_hyphens=False)
        if not lines:
            lines = [text]
        if len(lines) <= max_lines and all(_est_px(ln, fs, is_mono) <= max_px for ln in lines):
            return (lines, fs)
        fs = round(fs - 0.5, 1)

    fs = min_fs
    max_chars = max(6, int(max_px / (fs * factor)))
    lines = textwrap.wrap(text, width=max_chars, break_long_words=True, break_on_hyphens=True)
    if len(lines) > max_lines:
        kept = lines[:max_lines]
        kept[-1] = kept[-1][: max(1, max_chars - 1)].rstrip() + "…"
        lines = kept
    return (lines, fs)


def _marker_defs(prefix: str, tones: list[str]) -> str:
    defs = []
    for t in tones:
        col = _tone(t)["line"]
        defs.append(
            f'<marker id="{prefix}-arr-{_esc(t, attr=True)}" viewBox="0 0 10 10" refX="8" refY="5" '
            f'markerWidth="6" markerHeight="6" orient="auto">'
            f'<path d="M 0 1 L 10 5 L 0 9 z" fill="{col}"/></marker>'
        )
    return "<defs>" + "".join(defs) + "</defs>"


def _wrap_fig(spec: dict[str, Any], svg_inner: str, width: int, height: int, default_aria: str) -> str:
    label = _esc(spec.get("label") or "Diagram")
    title = _esc(spec.get("title") or "")
    aria = _esc(spec.get("aria_label") or default_aria or title or "Diagram", attr=True)
    caption = spec.get("caption")
    cap_html = f"\n  <figcaption>{_esc(caption)}</figcaption>" if caption else ""
    return (
        f'<figure class="diagram">\n'
        f'  <div class="fig-label"><span>{label}</span><span>{title}</span></div>\n'
        f'  <svg viewBox="0 0 {width} {height}" role="img" aria-label="{aria}">\n'
        f'{svg_inner}\n'
        f'  </svg>{cap_html}\n'
        f'</figure>'
    )


def _sequence(spec: dict[str, Any], idx: int) -> str:
    lanes_raw = spec.get("lanes") or []
    steps = spec.get("steps") or []
    if not (2 <= len(lanes_raw) <= 4):
        raise ValueError("sequence diagram requires 2 to 4 lanes")
    if not steps:
        raise ValueError("sequence diagram requires at least 1 step")

    width = 700
    prefix = f"d{idx}"
    lanes: list[dict[str, str]] = []
    for item in lanes_raw:
        if isinstance(item, str):
            lanes.append({"name": item, "tone": "oat"})
        else:
            lanes.append({"name": str(item.get("name", "")), "tone": str(item.get("tone", "oat"))})

    n = len(lanes)
    margin_x = 86 if n <= 3 else 78
    span = width - 2 * margin_x
    xs = [round(margin_x + (span * i) / (n - 1)) for i in range(n)]
    # Enforce >= 75px center-to-center lane gap
    if n > 1 and (xs[1] - xs[0]) < 75:
        raise ValueError("sequence lanes spacing below 75px minimum")
    box_w = min(168, max(124, int(span / n) - 18))

    y = 80
    step_positions: list[int] = []
    for st in steps:
        step_positions.append(y)
        has_msg = "from" in st and "to" in st and st.get("from") != st.get("to")
        if has_msg:
            y += 42
            if st.get("pill"):
                y += 32
            if st.get("badge"):
                y += 28
        else:
            y += 40

    height = max(220, y + 18)
    parts: list[str] = [_marker_defs(prefix, ["slate", "clay", "olive", "rust", "sky"])]

    # Optional background highlight bands drawn BEFORE lifelines and arrows
    for band in spec.get("bands") or []:
        fs_i = max(0, min(len(steps) - 1, int(band.get("from_step", 0))))
        ts_i = max(fs_i, min(len(steps) - 1, int(band.get("to_step", fs_i))))
        by1 = step_positions[fs_i] - 24
        by2 = step_positions[ts_i] + 22
        bt = _tone(band.get("tone"), "muted")
        parts.append(
            f'    <rect x="8" y="{by1}" width="{width - 16}" height="{by2 - by1}" rx="10" fill="{bt["fill"]}" stroke="{bt["stroke"]}" stroke-dasharray="4 3" opacity="0.65"/>'
        )
        if band.get("label"):
            parts.append(
                f'    <text x="18" y="{by1 + 14}" font-family="var(--mono)" font-size="9.5" font-weight="700" fill="{bt["text"]}">{_esc(band["label"])}</text>'
            )

    for i, lane in enumerate(lanes):
        cx = xs[i]
        t = _tone(lane["tone"], "oat")
        bx = cx - box_w // 2
        lines, lfs = _fit_text(lane["name"], box_w - 14, 12.5, is_mono=False, max_lines=1)
        parts.append(
            f'    <rect x="{bx}" y="10" width="{box_w}" height="34" rx="8" fill="{t["fill"]}" stroke="{t["stroke"]}" stroke-width="1.5"/>'
        )
        parts.append(
            f'    <text x="{cx}" y="31" text-anchor="middle" font-family="var(--sans)" font-size="{lfs}" font-weight="600" fill="var(--slate)">{_esc(lines[0])}</text>'
        )
        parts.append(
            f'    <line x1="{cx}" y1="44" x2="{cx}" y2="{height - 12}" stroke="var(--g300)" stroke-width="1.5" stroke-dasharray="4 4"/>'
        )

    for st, sy in zip(steps, step_positions):
        tone_name = str(st.get("tone") or "slate").lower()
        if tone_name not in ("slate", "clay", "olive", "rust", "sky"):
            tone_name = "slate"
        t = _tone(tone_name, "neutral")
        col = t["line"]

        f_idx = st.get("from")
        t_idx = st.get("to")

        if f_idx is None or t_idx is None or f_idx == t_idx:
            p_lane = int(st.get("pill_lane", f_idx if f_idx is not None else 0))
            if not (0 <= p_lane < n):
                raise ValueError(f"sequence pill_lane out of range: {p_lane}")
            cx = xs[p_lane]
            label_txt = str(st.get("pill") or st.get("text") or "")
            plines, pfs = _fit_text(label_txt, 224, 10.5, is_mono=True, max_lines=1)
            pw = max(116.0, _est_px(plines[0], pfs, True) + 20)
            px = max(8.0, min(width - pw - 8.0, cx - pw / 2))
            pt = _tone(st.get("pill_tone") or tone_name, "oat")
            parts.append(
                f'    <rect x="{px:.1f}" y="{sy - 12}" width="{pw:.1f}" height="24" rx="12" fill="{pt["fill"]}" stroke="{pt["stroke"]}"/>'
            )
            parts.append(
                f'    <text x="{px + pw / 2:.1f}" y="{sy + 4}" text-anchor="middle" font-family="var(--mono)" font-size="{pfs}" font-weight="600" fill="{pt["text"]}">{_esc(plines[0])}</text>'
            )
            continue

        if not (0 <= f_idx < n and 0 <= t_idx < n):
            raise ValueError(f"sequence lane index out of range: from={f_idx}, to={t_idx}")

        x1 = xs[f_idx]
        x2 = xs[t_idx]
        direction = 1 if x2 > x1 else -1
        mid_x = (x1 + x2) / 2
        txt = str(st.get("text") or "")

        if st.get("drop"):
            stop_x = int(x1 + (x2 - x1) * 0.54)
            parts.append(
                f'    <line x1="{x1}" y1="{sy}" x2="{stop_x}" y2="{sy}" stroke="{col}" stroke-width="1.8" stroke-dasharray="5 3"/>'
            )
            cx_x = stop_x - direction * 7
            parts.append(
                f'    <circle cx="{cx_x}" cy="{sy}" r="10" fill="var(--rust-bg)" stroke="var(--rust)" stroke-width="1.5"/>'
            )
            parts.append(
                f'    <text x="{cx_x}" y="{sy + 4}" text-anchor="middle" font-family="var(--mono)" font-size="12" font-weight="700" fill="var(--rust-tx)">&#215;</text>'
            )
            tx_server = (x1 + stop_x) / 2
            tlines, tfs = _fit_text(txt, max(120, abs(stop_x - x1) - 16), 10.5, is_mono=True, max_lines=1)
            lbl_w = _est_px(tlines[0], tfs, True) + 14
            lx = max(6.0, min(width - lbl_w - 6.0, tx_server - lbl_w / 2))
            parts.append(
                f'    <rect x="{lx:.1f}" y="{sy - 21}" width="{lbl_w:.1f}" height="16" rx="4" fill="var(--paper)" opacity="0.96"/>'
            )
            parts.append(
                f'    <text x="{lx + lbl_w / 2:.1f}" y="{sy - 9}" text-anchor="middle" font-family="var(--mono)" font-size="{tfs}" fill="{t["text"]}">{_esc(tlines[0])}</text>'
            )
            if st.get("drop_note"):
                tx_client = (stop_x + x2) / 2
                dlines, dfs = _fit_text(str(st["drop_note"]), max(100, abs(x2 - stop_x) - 18), 11, is_mono=False, max_lines=1)
                dw = _est_px(dlines[0], dfs, False) + 12
                dx = max(6.0, min(width - dw - 6.0, tx_client - dw / 2))
                parts.append(
                    f'    <rect x="{dx:.1f}" y="{sy - 8}" width="{dw:.1f}" height="16" rx="4" fill="var(--paper)" opacity="0.96"/>'
                )
                parts.append(
                    f'    <text x="{dx + dw / 2:.1f}" y="{sy + 4}" text-anchor="middle" font-family="var(--sans)" font-size="{dfs}" fill="var(--rust-tx)">{_esc(dlines[0])}</text>'
                )
        else:
            sx = x1 + direction * 2
            ex = x2 - direction * 6
            dash = ' stroke-dasharray="5 3"' if st.get("dashed") else ""
            parts.append(
                f'    <line x1="{sx}" y1="{sy}" x2="{ex}" y2="{sy}" stroke="{col}" stroke-width="1.8"{dash} marker-end="url(#{prefix}-arr-{tone_name})"/>'
            )
            text_fill = t["text"] if tone_name in ("olive", "rust") else "var(--slate)"
            weight = ' font-weight="700"' if st.get("bold") else ""
            tlines, tfs = _fit_text(txt, max(160, abs(x2 - x1) + 40), 10.5, is_mono=True, max_lines=1)
            lbl_w = _est_px(tlines[0], tfs, True) + 16
            lx = max(6.0, min(width - lbl_w - 6.0, mid_x - lbl_w / 2))
            parts.append(
                f'    <rect x="{lx:.1f}" y="{sy - 20}" width="{lbl_w:.1f}" height="16" rx="4" fill="var(--paper)" opacity="0.96"/>'
            )
            parts.append(
                f'    <text x="{lx + lbl_w / 2:.1f}" y="{sy - 8}" text-anchor="middle" font-family="var(--mono)" font-size="{tfs}"{weight} fill="{text_fill}">{_esc(tlines[0])}</text>'
            )

        if st.get("badge"):
            btxt = str(st["badge"])
            blines, bfs = _fit_text(btxt, 240, 11, is_mono=False, max_lines=1)
            bw = max(120.0, _est_px(blines[0], bfs, False) + 22)
            bx = max(8.0, min(width - bw - 8.0, mid_x - bw / 2))
            bt = _tone(st.get("badge_tone") or "olive", "olive")
            by = sy + 8
            parts.append(
                f'    <rect x="{bx:.1f}" y="{by}" width="{bw:.1f}" height="22" rx="11" fill="{bt["fill"]}" stroke="{bt["stroke"]}"/>'
            )
            parts.append(
                f'    <text x="{bx + bw / 2:.1f}" y="{by + 15}" text-anchor="middle" font-family="var(--sans)" font-size="{bfs}" font-weight="600" fill="{bt["text"]}">{_esc(blines[0])}</text>'
            )

        if st.get("pill"):
            p_lane = int(st.get("pill_lane", t_idx))
            if not (0 <= p_lane < n):
                raise ValueError(f"sequence pill_lane out of range: {p_lane}")
            px_center = xs[p_lane]
            ptxt = str(st["pill"])
            plines, pfs = _fit_text(ptxt, 210, 10.5, is_mono=True, max_lines=1)
            pw = max(112.0, _est_px(plines[0], pfs, True) + 20)
            px = max(8.0, min(width - pw - 8.0, px_center - pw / 2))
            pt = _tone(st.get("pill_tone") or tone_name, "oat")
            py = sy + 12
            parts.append(
                f'    <rect x="{px:.1f}" y="{py}" width="{pw:.1f}" height="24" rx="12" fill="{pt["fill"]}" stroke="{pt["stroke"]}"/>'
            )
            parts.append(
                f'    <text x="{px + pw / 2:.1f}" y="{py + 16}" text-anchor="middle" font-family="var(--mono)" font-size="{pfs}" font-weight="600" fill="{pt["text"]}">{_esc(plines[0])}</text>'
            )

    default_aria = f"{spec.get('title', 'Sequence')} across {', '.join(l['name'] for l in lanes)}"
    return _wrap_fig(spec, "\n".join(parts), width, height, default_aria)


def _draw_node(x: float, y: float, w: float, h: float, node: dict[str, Any], compact: bool = False) -> list[str]:
    t = _tone(node.get("tone"), "neutral")
    avail = max(44.0, w - 14.0)
    tlines, tfs = _fit_text(str(node.get("title") or ""), avail, 12.0 if compact else 13.0, is_mono=False, max_lines=1)
    sub = str(node.get("sub") or "")
    meta = str(node.get("meta") or "")
    slines, sfs = _fit_text(sub, avail, 10.0 if compact else 10.5, is_mono=bool(meta), max_lines=2) if sub else ([], 10.0)
    mlines, mfs = _fit_text(meta, avail, 10.0, is_mono=False, max_lines=1) if meta else ([], 10.0)
    cx = x + w / 2

    out = [
        f'    <rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="9" fill="{t["fill"]}" stroke="{t["stroke"]}" stroke-width="1.5"/>'
    ]
    if slines and mlines:
        out.append(f'    <text x="{cx:.1f}" y="{y + 21:.1f}" text-anchor="middle" font-family="var(--sans)" font-size="{tfs}" font-weight="600" fill="var(--slate)">{_esc(tlines[0])}</text>')
        for li, sl in enumerate(slines):
            out.append(f'    <text x="{cx:.1f}" y="{y + 38 + li * 13:.1f}" text-anchor="middle" font-family="var(--mono)" font-size="{sfs}" fill="{t["text"] if node.get("tone") == "clay" else "var(--g500)"}">{_esc(sl)}</text>')
        meta_y = y + (66 if len(slines) > 1 else 58)
        out.append(f'    <text x="{cx:.1f}" y="{meta_y:.1f}" text-anchor="middle" font-family="var(--sans)" font-size="{mfs}" fill="var(--g500)">{_esc(mlines[0])}</text>')
    elif slines:
        if len(slines) == 1:
            out.append(f'    <text x="{cx:.1f}" y="{y + h * 0.43:.1f}" text-anchor="middle" font-family="var(--sans)" font-size="{tfs}" font-weight="600" fill="var(--slate)">{_esc(tlines[0])}</text>')
            out.append(f'    <text x="{cx:.1f}" y="{y + h * 0.74:.1f}" text-anchor="middle" font-family="var(--sans)" font-size="{sfs}" fill="{t["sub"]}">{_esc(slines[0])}</text>')
        else:
            out.append(f'    <text x="{cx:.1f}" y="{y + 20:.1f}" text-anchor="middle" font-family="var(--sans)" font-size="{tfs}" font-weight="600" fill="var(--slate)">{_esc(tlines[0])}</text>')
            for li, sl in enumerate(slines):
                out.append(f'    <text x="{cx:.1f}" y="{y + 36 + li * 12.5:.1f}" text-anchor="middle" font-family="var(--sans)" font-size="{sfs}" fill="{t["sub"]}">{_esc(sl)}</text>')
    else:
        out.append(f'    <text x="{cx:.1f}" y="{y + h / 2 + 4:.1f}" text-anchor="middle" font-family="var(--sans)" font-size="{tfs}" font-weight="600" fill="var(--slate)">{_esc(tlines[0])}</text>')
    return out


def _pipeline(spec: dict[str, Any], idx: int) -> str:
    width = 700
    prefix = f"d{idx}"
    rows = spec.get("rows")
    if not rows:
        flat = spec.get("nodes") or []
        if not flat:
            raise ValueError("pipeline diagram requires 'rows' or 'nodes'")
        if len(flat) <= 4:
            rows = [{"heading": spec.get("heading", ""), "nodes": flat, "branches": spec.get("branches") or []}]
        else:
            mid = (len(flat) + 1) // 2
            rows = [
                {"heading": spec.get("row1_heading", "STAGE 1"), "nodes": flat[:mid]},
                {"heading": spec.get("row2_heading", "STAGE 2"), "nodes": flat[mid:], "branches": spec.get("branches") or []},
            ]

    parts: list[str] = [_marker_defs(prefix, ["slate", "clay", "olive"])]
    y = 14
    prev_row_end: tuple[float, float] | None = None

    for r_i, row in enumerate(rows):
        heading = row.get("heading")
        if heading:
            parts.append(
                f'    <text x="12" y="{y + 6}" font-family="var(--mono)" font-size="10.5" font-weight="700" fill="var(--g500)">{_esc(heading)}</text>'
            )
            y += 16

        nodes = row.get("nodes") or []
        group = row.get("group")
        branches = row.get("branches") or []

        left_w = (416 if (group and len(group.get("nodes") or []) <= 2) else 454) if branches else 676
        needs_tall = any(len(str(b.get("sub") or "")) > 24 for b in branches) or any(
            len(str(n.get("sub") or "")) > 20 and n.get("meta") for n in (group.get("nodes") if group else nodes)
        )
        row_h = 132 if (group or len(branches) >= 2) and needs_tall else (114 if (group or len(branches) >= 2) else (84 if needs_tall else 74))
        gap = 20

        if prev_row_end is not None:
            px, py = prev_row_end
            target_x = 12 + left_w / 2
            turn_y = y - 16
            parts.append(
                f'    <path d="M {px:.1f} {py:.1f} L {px:.1f} {turn_y:.1f} L {target_x:.1f} {turn_y:.1f} L {target_x:.1f} {y - 2:.1f}" '
                f'fill="none" stroke="var(--clay)" stroke-width="1.8" marker-end="url(#{prefix}-arr-clay)"/>'
            )

        if group:
            g_title = group.get("heading") or ""
            g_nodes = group.get("nodes") or []
            if not g_nodes:
                raise ValueError("pipeline group requires nodes")
            if g_title and not heading:
                parts.append(
                    f'    <text x="12" y="{y - 8}" font-family="var(--mono)" font-size="10.5" font-weight="700" fill="var(--g500)">{_esc(g_title)}</text>'
                )
            parts.append(
                f'    <rect x="12" y="{y}" width="{left_w}" height="{row_h}" rx="12" fill="var(--g50)" stroke="var(--slate)" stroke-width="1.5"/>'
            )
            inner_pad = 12
            inner_gap = 14
            m = len(g_nodes)
            nw = (left_w - 2 * inner_pad - inner_gap * (m - 1)) / m
            for j, gn in enumerate(g_nodes):
                nx = 12 + inner_pad + j * (nw + inner_gap)
                parts.extend(_draw_node(nx, y + 16, nw, row_h - 32, gn, compact=True))
                if j < m - 1:
                    ax1 = nx + nw
                    ax2 = ax1 + inner_gap - 3
                    ay = y + row_h / 2
                    parts.append(
                        f'    <line x1="{ax1:.1f}" y1="{ay:.1f}" x2="{ax2:.1f}" y2="{ay:.1f}" stroke="var(--slate)" stroke-width="1.4" marker-end="url(#{prefix}-arr-slate)"/>'
                    )
            prev_row_end = (12 + left_w / 2, y + row_h)
        else:
            if not nodes:
                raise ValueError("pipeline row requires nodes")
            m = len(nodes)
            nw = (left_w - gap * (m - 1)) / m
            for j, nd in enumerate(nodes):
                nx = 12 + j * (nw + gap)
                parts.extend(_draw_node(nx, y, nw, row_h, nd, compact=(m > 4)))
                if j < m - 1:
                    ax1 = nx + nw
                    ax2 = ax1 + gap - 4
                    ay = y + row_h / 2
                    parts.append(
                        f'    <line x1="{ax1:.1f}" y1="{ay:.1f}" x2="{ax2:.1f}" y2="{ay:.1f}" stroke="var(--slate)" stroke-width="1.6" marker-end="url(#{prefix}-arr-slate)"/>'
                    )
            last_cx = 12 + (m - 1) * (nw + gap) + nw / 2
            prev_row_end = (last_cx, y + row_h)

        if branches:
            bx = 12 + left_w + 34
            bw = 688 - bx
            b_head = row.get("branches_heading")
            if b_head:
                parts.append(
                    f'    <text x="{bx}" y="{y - 8}" font-family="var(--mono)" font-size="10.5" font-weight="700" fill="var(--g500)">{_esc(b_head)}</text>'
                )
            b_gap = 10
            bh = (row_h - b_gap * (len(branches) - 1)) / len(branches)
            for k, br in enumerate(branches):
                by = y + k * (bh + b_gap)
                parts.extend(_draw_node(bx, by, bw, bh, br, compact=True))
                ay = by + bh / 2
                parts.append(
                    f'    <line x1="{12 + left_w}" y1="{ay:.1f}" x2="{bx - 4}" y2="{ay:.1f}" stroke="var(--slate)" stroke-width="1.6" marker-end="url(#{prefix}-arr-slate)"/>'
                )

        y += row_h + (42 if r_i < len(rows) - 1 else 14)

    height = y
    default_aria = str(spec.get("title") or "Pipeline diagram")
    return _wrap_fig(spec, "\n".join(parts), width, height, default_aria)


def _lanes(spec: dict[str, Any], idx: int) -> str:
    rows = spec.get("rows") or []
    if not rows:
        raise ValueError("lanes diagram requires 'rows'")
    width = 700
    lane_x = 138
    lane_w = 552
    parts: list[str] = []
    y = 14

    for row in rows:
        tracks = row.get("tracks")
        if not tracks:
            tracks = [{"blocks": row.get("blocks") or [], "note": row.get("note")}]

        n_tracks = len(tracks)
        track_h = 28 if n_tracks == 1 else 23
        track_gap = 6
        pad_y = 8
        box_h = max(44, pad_y * 2 + n_tracks * track_h + max(0, n_tracks - 1) * track_gap)

        rt = _tone(row.get("tone"), "muted")
        nlines, nfs = _fit_text(str(row.get("name", "")), lane_x - 16, 12.0, is_mono=True, max_lines=1)
        parts.append(
            f'    <text x="10" y="{y + 20}" font-family="var(--mono)" font-size="{nfs}" font-weight="700" fill="var(--slate)">{_esc(nlines[0])}</text>'
        )
        if row.get("sub"):
            slines, sfs = _fit_text(str(row["sub"]), lane_x - 16, 11.0, is_mono=False, max_lines=1)
            parts.append(
                f'    <text x="10" y="{y + 36}" font-family="var(--sans)" font-size="{sfs}" fill="var(--g500)">{_esc(slines[0])}</text>'
            )

        parts.append(
            f'    <rect x="{lane_x}" y="{y}" width="{lane_w}" height="{box_h}" rx="8" fill="var(--g50)" stroke="{rt["stroke"]}"/>'
        )

        for ti, tr in enumerate(tracks):
            ty = y + pad_y + ti * (track_h + track_gap)
            cur_x = lane_x + 10
            if tr.get("label"):
                llines, lfs = _fit_text(str(tr["label"]), 56, 10.0, is_mono=True, max_lines=1)
                parts.append(
                    f'    <text x="{cur_x}" y="{ty + track_h * 0.68:.1f}" font-family="var(--mono)" font-size="{lfs}" fill="var(--g500)">{_esc(llines[0])}</text>'
                )
                cur_x += 62

            blocks = tr.get("blocks") or []
            gap = 8
            avail = (lane_x + lane_w - 10) - cur_x - gap * max(0, len(blocks) - 1)
            note_txt = str(tr.get("note") or "")
            n_lines, n_fs = _fit_text(note_txt, 175, 11.0, is_mono=False, max_lines=1) if note_txt else ([""], 11.0)
            note_reserve = (_est_px(n_lines[0], n_fs, False) + 14) if note_txt else 0.0

            explicit = sum(float(b.get("width", 0)) for b in blocks)
            auto_blocks = [b for b in blocks if not b.get("width")]
            if explicit == 0 and blocks:
                weights = [max(4, len(str(b.get("text", "")))) for b in blocks]
                total_w = sum(weights)
                use_avail = max(80.0, avail - note_reserve)
                widths = [max(42.0, use_avail * (w / total_w)) for w in weights]
            else:
                rem = max(40.0, avail - note_reserve - explicit)
                widths = [
                    float(b["width"]) if b.get("width") else rem / max(1, len(auto_blocks))
                    for b in blocks
                ]

            for bi, blk in enumerate(blocks):
                bw = widths[bi]
                bt = _tone(blk.get("tone"), "oat")
                dash = ' stroke-dasharray="4 2"' if blk.get("dashed") else ""
                parts.append(
                    f'    <rect x="{cur_x:.1f}" y="{ty}" width="{bw:.1f}" height="{track_h}" rx="5" fill="{bt["fill"]}" stroke="{bt["stroke"]}"{dash}/>'
                )
                btxt = str(blk.get("text") or "")
                base_fs = 10.5 if track_h < 25 else 11.0
                blines, bfs = _fit_text(btxt, max(24.0, bw - 12.0), base_fs, is_mono=True, max_lines=1)
                fw = ' font-weight="700"' if blk.get("bold") else ""
                tcol = bt["text"] if blk.get("tone") in ("rust", "olive", "amber") else ("var(--g500)" if blk.get("tone") == "muted" else "var(--slate)")
                parts.append(
                    f'    <text x="{cur_x + bw / 2:.1f}" y="{ty + track_h * 0.66:.1f}" text-anchor="middle" font-family="var(--mono)" font-size="{bfs}"{fw} fill="{tcol}">{_esc(blines[0])}</text>'
                )
                cur_x += bw + gap

            if note_txt:
                nt = _tone(tr.get("note_tone") or "olive", "olive")
                parts.append(
                    f'    <text x="{cur_x + 4:.1f}" y="{ty + track_h * 0.68:.1f}" font-family="var(--sans)" font-size="{n_fs}" font-weight="600" fill="{nt["text"]}">{_esc(n_lines[0])}</text>'
                )

        y += box_h + 18

    height = y
    default_aria = str(spec.get("title") or "Lane timeline comparison")
    return _wrap_fig(spec, "\n".join(parts), width, height, default_aria)


def _concept_map(spec: dict[str, Any], idx: int) -> str:
    cards = spec.get("cards") or []
    if not (2 <= len(cards) <= 3):
        raise ValueError("concept-map diagram requires 2 or 3 cards")
    width = 700
    prefix = f"d{idx}"
    n = len(cards)
    gap = 40 if n == 3 else 68
    card_w = (width - 20 - gap * (n - 1)) / n
    item_rect_w = card_w - 20
    item_avail = item_rect_w - 14

    card_heights: list[int] = []
    for c in cards:
        h = 68
        for item in c.get("items") or []:
            if isinstance(item, dict) and item.get("code"):
                lines = [str(l) for l in item["code"]]
                h += max(36, 14 + len(lines) * 16) + 8
            else:
                txt = str(item.get("text") if isinstance(item, dict) else item)
                wlines, _ = _fit_text(txt, item_avail, 11.5, is_mono=False, max_lines=2)
                h += (44 if len(wlines) > 1 else 34) + 8
        card_heights.append(h)

    card_h = max(150, max(card_heights))
    has_footer = bool(spec.get("footer_note"))
    height = card_h + (54 if has_footer else 30)

    parts: list[str] = [_marker_defs(prefix, ["clay", "olive", "slate"])]

    for i, card in enumerate(cards):
        cx = 10 + i * (card_w + gap)
        cy = 18
        ct = _tone(card.get("tone"), "muted")
        dash = ' stroke-dasharray="5 3"' if card.get("dashed") else ""
        parts.append(
            f'    <rect x="{cx:.1f}" y="{cy}" width="{card_w:.1f}" height="{card_h}" rx="12" fill="{ct["fill"]}" stroke="{ct["stroke"]}" stroke-width="1.5"{dash}/>'
        )
        mid = cx + card_w / 2
        if card.get("kicker"):
            kcol = ct["text"] if card.get("tone") in ("clay", "olive", "rust") else "var(--clay)"
            klines, kfs = _fit_text(str(card["kicker"]), card_w - 16, 10.5, is_mono=True, max_lines=1)
            parts.append(
                f'    <text x="{mid:.1f}" y="{cy + 24}" text-anchor="middle" font-family="var(--mono)" font-size="{kfs}" font-weight="700" fill="{kcol}">{_esc(klines[0])}</text>'
            )
        tlines, tfs = _fit_text(str(card.get("title", "")), card_w - 16, 16.0, is_mono=False, max_lines=1)
        parts.append(
            f'    <text x="{mid:.1f}" y="{cy + 44}" text-anchor="middle" font-family="var(--serif)" font-size="{tfs}" fill="var(--slate)">{_esc(tlines[0])}</text>'
        )

        iy = cy + 60
        for item in card.get("items") or []:
            if isinstance(item, dict) and item.get("code"):
                lines = [str(l) for l in item["code"]]
                bh = max(36, 14 + len(lines) * 16)
                fitted_lines = []
                mono_fs = 10.5
                for ln in lines:
                    fl, fsz = _fit_text(ln, item_avail, 10.5, is_mono=True, max_lines=1)
                    fitted_lines.append(fl[0])
                    mono_fs = min(mono_fs, fsz)
                parts.append(
                    f'    <rect x="{cx + 10:.1f}" y="{iy}" width="{item_rect_w:.1f}" height="{bh}" rx="6" fill="var(--paper)" stroke="var(--g300)"/>'
                )
                for li, ln in enumerate(fitted_lines):
                    parts.append(
                        f'    <text x="{cx + 17:.1f}" y="{iy + 17 + li * 16}" font-family="var(--mono)" font-size="{mono_fs}" fill="var(--slate)">{_esc(ln)}</text>'
                    )
                iy += bh + 8
            else:
                txt = str(item.get("text") if isinstance(item, dict) else item)
                wlines, wfs = _fit_text(txt, item_avail, 11.5, is_mono=False, max_lines=2)
                bh = 44 if len(wlines) > 1 else 34
                parts.append(
                    f'    <rect x="{cx + 10:.1f}" y="{iy}" width="{item_rect_w:.1f}" height="{bh}" rx="6" fill="var(--paper)" stroke="var(--g200)"/>'
                )
                if len(wlines) == 1:
                    parts.append(
                        f'    <text x="{mid:.1f}" y="{iy + 21}" text-anchor="middle" font-family="var(--sans)" font-size="{wfs}" fill="var(--g700)">{_esc(wlines[0])}</text>'
                    )
                else:
                    parts.append(
                        f'    <text x="{mid:.1f}" y="{iy + 18}" text-anchor="middle" font-family="var(--sans)" font-size="{min(11.0, wfs)}" fill="var(--g700)">{_esc(wlines[0])}</text>'
                    )
                    parts.append(
                        f'    <text x="{mid:.1f}" y="{iy + 33}" text-anchor="middle" font-family="var(--sans)" font-size="{min(11.0, wfs)}" fill="var(--g700)">{_esc(wlines[1])}</text>'
                    )
                iy += bh + 8

        if i < n - 1:
            ax1 = cx + card_w + 2
            ax2 = cx + card_w + gap - 4
            mode = str(spec.get("arrows") or "bidirectional")
            parts.append(
                f'    <line x1="{ax1:.1f}" y1="{cy + 66}" x2="{ax2:.1f}" y2="{cy + 66}" stroke="var(--clay)" stroke-width="1.8" marker-end="url(#{prefix}-arr-clay)"/>'
            )
            if mode == "bidirectional":
                parts.append(
                    f'    <line x1="{ax2 + 2:.1f}" y1="{cy + 106}" x2="{ax1 + 2:.1f}" y2="{cy + 106}" stroke="var(--olive)" stroke-width="1.8" marker-end="url(#{prefix}-arr-olive)"/>'
                )

    if has_footer:
        flines, ffs = _fit_text(str(spec["footer_note"]), width - 24, 12.0, is_mono=False, max_lines=1)
        parts.append(
            f'    <text x="350" y="{height - 12}" text-anchor="middle" font-family="var(--sans)" font-size="{ffs}" fill="var(--g500)">{_esc(flines[0])}</text>'
        )

    default_aria = str(spec.get("title") or "Concept relationship diagram")
    return _wrap_fig(spec, "\n".join(parts), width, height, default_aria)


def _stack(spec: dict[str, Any], idx: int) -> str:
    cols = spec.get("columns")
    if not cols:
        layers = spec.get("layers") or []
        if not layers:
            raise ValueError("stack diagram requires 'columns' or 'layers'")
        cols = [{"heading": spec.get("heading", ""), "layers": layers}]
    if not (1 <= len(cols) <= 2):
        raise ValueError("stack diagram supports 1 or 2 columns")

    width = 700
    n = len(cols)
    gap = 28
    col_w = (width - 24 - gap * (n - 1)) / n
    layer_gap = 10
    top_y = 34 if any(c.get("heading") for c in cols) else 14

    max_layers = max(len(c.get("layers") or []) for c in cols)
    row_heights = [48] * max_layers
    wrapped_names: dict[tuple[int, int], tuple[str, float]] = {}
    wrapped_details: dict[tuple[int, int], tuple[list[str], float]] = {}
    badge_specs: dict[tuple[int, int], tuple[str, float, float]] = {}

    for ci, col in enumerate(cols):
        for li, lyr in enumerate(col.get("layers") or []):
            btxt = str(lyr.get("badge") or "")
            if btxt:
                blines, bfs = _fit_text(btxt, 108, 10.5, is_mono=True, max_lines=1)
                bw = max(62.0, _est_px(blines[0], bfs, True) + 18)
                badge_specs[(ci, li)] = (blines[0], bw, bfs)
            else:
                bw = 0.0
                badge_specs[(ci, li)] = ("", 0.0, 10.5)

            avail_px = col_w - 28 - (bw + 14 if bw else 0)
            nlines, nfs = _fit_text(str(lyr.get("name") or ""), avail_px, 12.0, is_mono=True, max_lines=1)
            wrapped_names[(ci, li)] = (nlines[0], nfs)
            dlines, dfs = _fit_text(str(lyr.get("detail") or ""), avail_px, 11.5, is_mono=False, max_lines=2)
            wrapped_details[(ci, li)] = (dlines, dfs)
            if len(dlines) > 1:
                row_heights[li] = max(row_heights[li], 60)

    height = top_y + sum(row_heights) + max(0, max_layers - 1) * layer_gap + 18

    parts: list[str] = []
    for ci, col in enumerate(cols):
        cx = 12 + ci * (col_w + gap)
        if col.get("heading"):
            ct = _tone(col.get("tone"), "neutral")
            hcol = ct["text"] if col.get("tone") in ("clay", "olive", "rust") else "var(--g500)"
            hlines, hfs = _fit_text(str(col["heading"]).upper(), col_w - 8, 11.0, is_mono=True, max_lines=1)
            parts.append(
                f'    <text x="{cx}" y="22" font-family="var(--mono)" font-size="{hfs}" font-weight="700" fill="{hcol}">{_esc(hlines[0])}</text>'
            )
        ly = top_y
        for li, lyr in enumerate(col.get("layers") or []):
            lh = row_heights[li]
            lt = _tone(lyr.get("tone"), "neutral")
            parts.append(
                f'    <rect x="{cx:.1f}" y="{ly}" width="{col_w:.1f}" height="{lh}" rx="8" fill="{lt["fill"]}" stroke="{lt["stroke"]}" stroke-width="1.5"/>'
            )
            name_txt, nfs = wrapped_names[(ci, li)]
            parts.append(
                f'    <text x="{cx + 14:.1f}" y="{ly + 20}" font-family="var(--mono)" font-size="{nfs}" font-weight="700" fill="var(--slate)">{_esc(name_txt)}</text>'
            )
            dlines, dfs = wrapped_details[(ci, li)]
            for di, dl in enumerate(dlines):
                parts.append(
                    f'    <text x="{cx + 14:.1f}" y="{ly + 36 + di * 14}" font-family="var(--sans)" font-size="{dfs}" fill="var(--g700)">{_esc(dl)}</text>'
                )
            btxt, bw, bfs = badge_specs[(ci, li)]
            if btxt:
                bx = cx + col_w - bw - 12
                by = ly + (lh - 22) / 2
                parts.append(
                    f'    <rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="22" rx="11" fill="var(--paper)" stroke="{lt["stroke"]}"/>'
                )
                parts.append(
                    f'    <text x="{bx + bw / 2:.1f}" y="{by + 15:.1f}" text-anchor="middle" font-family="var(--mono)" font-size="{bfs}" font-weight="600" fill="{lt["text"]}">{_esc(btxt)}</text>'
                )
            ly += lh + layer_gap

    default_aria = str(spec.get("title") or "Layered stack diagram")
    return _wrap_fig(spec, "\n".join(parts), width, height, default_aria)


RENDERERS = {
    "sequence": _sequence,
    "pipeline": _pipeline,
    "lanes": _lanes,
    "concept-map": _concept_map,
    "concept": _concept_map,
    "stack": _stack,
}


def render_diagram(spec: dict[str, Any], index: int = 1) -> str:
    """Render a diagram JSON spec dict into a complete <figure class="diagram"> HTML block."""
    if not isinstance(spec, dict):
        raise ValueError("diagram spec must be a JSON object")
    kind = str(spec.get("type") or "").strip().lower()
    if kind not in RENDERERS:
        valid = ", ".join(sorted(k for k in RENDERERS if k != "concept"))
        raise ValueError(f"unknown diagram type '{kind}'; expected one of: {valid}")
    return RENDERERS[kind](spec, index)
