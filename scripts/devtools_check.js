() => {
  const docEl = document.documentElement;
  const scrollWidth = docEl.scrollWidth;
  const innerWidth = window.innerWidth;
  const theme = docEl.getAttribute("data-theme") || "light";

  const svgIssues = [];
  document.querySelectorAll("svg").forEach((svg, idx) => {
    const vb = svg.viewBox && svg.viewBox.baseVal;
    const vx = vb ? vb.x : 0;
    const vy = vb ? vb.y : 0;
    const vw = vb && vb.width ? vb.width : svg.getBoundingClientRect().width;
    const vh = vb && vb.height ? vb.height : svg.getBoundingClientRect().height;

    const rects = Array.from(svg.querySelectorAll("rect"))
      .map((r) => {
        const op = parseFloat(r.getAttribute("opacity") || "1");
        const box = r.getBBox();
        return { box, op };
      })
      .filter(({ box, op }) => op >= 0.99 && box.height > 18 && box.width > 0)
      .map(({ box }) => box);

    const textBoxes = [];
    svg.querySelectorAll("text").forEach((t) => {
      const txt = (t.textContent || "").trim();
      if (!txt) return;
      const b = t.getBBox();
      if (b.width <= 0 || b.height <= 0) return;

      if (b.x < vx - 0.5 || b.x + b.width > vx + vw + 0.5 || b.y < vy - 0.5 || b.y + b.height > vy + vh + 0.5) {
        svgIssues.push({
          svg: idx + 1,
          kind: "viewBox-overflow",
          text: txt,
          box: [b.x, b.y, b.x + b.width, b.y + b.height].map((n) => +n.toFixed(1)),
          viewBox: [vx, vy, vw, vh],
        });
      }

      const cx = b.x + b.width / 2;
      const cy = b.y + b.height / 2;
      const enclosing = rects.filter(
        (r) => cx >= r.x && cx <= r.x + r.width && cy >= r.y && cy <= r.y + r.height
      );
      if (enclosing.length) {
        enclosing.sort((a, z) => a.width * a.height - z.width * z.height);
        const r = enclosing[0];
        const padL = b.x - r.x;
        const padR = r.x + r.width - (b.x + b.width);
        if (padL < 5.5 || padR < 5.5) {
          svgIssues.push({
            svg: idx + 1,
            kind: "rect-padding",
            text: txt,
            padL: +padL.toFixed(1),
            padR: +padR.toFixed(1),
          });
        }
      }

      textBoxes.push({ txt, b });
    });

    for (let i = 0; i < textBoxes.length; i++) {
      for (let j = i + 1; j < textBoxes.length; j++) {
        const A = textBoxes[i].b;
        const B = textBoxes[j].b;
        const ox = Math.min(A.x + A.width, B.x + B.width) - Math.max(A.x, B.x);
        const oy = Math.min(A.y + A.height, B.y + B.height) - Math.max(A.y, B.y);
        if (ox > 2 && oy > 2) {
          svgIssues.push({
            svg: idx + 1,
            kind: "text-overlap",
            a: textBoxes[i].txt,
            b: textBoxes[j].txt,
            ox: +ox.toFixed(1),
            oy: +oy.toFixed(1),
          });
        }
      }
    }
  });

  const wireIssues = [];
  document.querySelectorAll(".wire-row").forEach((row, idx) => {
    const code = row.querySelector(".wire-code");
    const ann = row.querySelector(".wire-ann");
    if (code) {
      if (code.scrollWidth > code.clientWidth + 2) {
        wireIssues.push({
          row: idx + 1,
          kind: "wire-code-scroll",
          scrollW: code.scrollWidth,
          clientW: code.clientWidth,
          text: (code.textContent || "").slice(0, 48),
        });
      }
      if (ann) {
        const cr = code.getBoundingClientRect();
        const ar = ann.getBoundingClientRect();
        if (Math.abs(cr.top - ar.top) < 20 && cr.right > ar.left + 1) {
          wireIssues.push({
            row: idx + 1,
            kind: "wire-bleed",
            codeRight: +cr.right.toFixed(1),
            annLeft: +ar.left.toFixed(1),
          });
        }
      }
    }
  });

  document.querySelectorAll("pre.code-pre").forEach((pre, idx) => {
    if (pre.scrollWidth > pre.clientWidth + 2) {
      wireIssues.push({
        pre: idx + 1,
        kind: "pre-horizontal-scroll",
        scrollW: pre.scrollWidth,
        clientW: pre.clientWidth,
      });
    }
  });

  const overflowElements = [];
  document.querySelectorAll("main > *, .toc, figure.diagram, .code-card, .table-wrap").forEach((el) => {
    const r = el.getBoundingClientRect();
    if (r.width === 0) return;
    if (r.right > innerWidth + 1.5 || r.left < -1.5) {
      overflowElements.push({
        tag: el.tagName.toLowerCase(),
        cls: el.className,
        left: +r.left.toFixed(1),
        right: +r.right.toFixed(1),
        innerWidth,
      });
    }
  });

  return {
    viewport: `${innerWidth}x${window.innerHeight}`,
    theme,
    scrollWidth,
    innerWidth,
    horizontalOverflow: scrollWidth > innerWidth,
    svgIssues,
    wireIssues,
    overflowElements,
  };
}
