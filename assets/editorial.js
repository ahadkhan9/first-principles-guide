(function () {
  /* Reading progress bar */
  const progress = document.getElementById("progress");
  function updateProgress() {
    if (!progress) return;
    const h = document.documentElement;
    const max = h.scrollHeight - h.clientHeight;
    progress.style.width = max > 0 ? Math.min(100, (window.scrollY / max) * 100) + "%" : "0%";
  }
  window.addEventListener("scroll", updateProgress, { passive: true });
  window.addEventListener("resize", updateProgress);
  updateProgress();

  /* Active TOC section tracking */
  const links = Array.from(document.querySelectorAll(".toc a"));
  const sections = links
    .map((a) => document.querySelector(a.getAttribute("href")))
    .filter(Boolean);

  if ("IntersectionObserver" in window && sections.length) {
    const io = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) {
            links.forEach((a) =>
              a.classList.toggle("active", a.getAttribute("href") === "#" + entry.target.id)
            );
          }
        }
      },
      { rootMargin: "-15% 0px -70% 0px" }
    );
    sections.forEach((sec) => io.observe(sec));
  }

  /* Light / Dark theme toggle */
  const themeBtn = document.getElementById("themeBtn");
  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    if (themeBtn) themeBtn.textContent = theme === "dark" ? "Light" : "Dark";
  }

  try {
    const saved = localStorage.getItem("fpg-theme");
    if (saved === "light" || saved === "dark") applyTheme(saved);
  } catch (_) {}

  if (themeBtn) {
    themeBtn.addEventListener("click", () => {
      const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
      applyTheme(next);
      try {
        localStorage.setItem("fpg-theme", next);
      } catch (_) {}
    });
  }

  /* Clipboard helper with legacy fallback & rapid-click guard */
  function copyText(btn, text) {
    if (!btn.dataset.orig) btn.dataset.orig = btn.textContent;
    function flash() {
      btn.textContent = "\u2713 Copied";
      btn.classList.add("copied");
      clearTimeout(btn._t);
      btn._t = setTimeout(() => {
        btn.textContent = btn.dataset.orig;
        btn.classList.remove("copied");
      }, 1800);
    }
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(flash).catch(fallback);
    } else {
      fallback();
    }
    function fallback() {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      try {
        document.execCommand("copy");
        flash();
      } catch (_) {}
      document.body.removeChild(ta);
    }
  }

  document.querySelectorAll("[data-copy]").forEach((btn) => {
    btn.addEventListener("click", () => copyText(btn, btn.getAttribute("data-copy") || ""));
  });

  const copyNotesBtn = document.querySelector("#copyNotesBtn");
  const cheatEl = document.querySelector("#cheat-sheet-data");
  if (copyNotesBtn && cheatEl) {
    let text = "";
    try {
      const parsed = JSON.parse(cheatEl.textContent || "[]");
      text = Array.isArray(parsed) ? parsed.join("\n") : String(parsed || "");
    } catch (_) {
      text = "";
    }
    if (text) {
      copyNotesBtn.addEventListener("click", () => copyText(copyNotesBtn, text));
    }
  }
})();
