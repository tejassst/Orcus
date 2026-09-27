// Orcus pause toggle — stop acting on gesture/voice input without shutting the
// app down (camera + mic keep running, events are dropped). Handy for demos:
// pause while you talk, resume to run a command. Isolated file + one <script>.
(function () {
  const btn = document.createElement("button");
  btn.type = "button";
  btn.textContent = "Pause detection";
  btn.setAttribute("aria-label", "Pause acting on voice and gesture input");
  Object.assign(btn.style, {
    position: "fixed", left: "24px", bottom: "72px", zIndex: "60",
    padding: "12px 20px", fontSize: "1rem", fontWeight: "700",
    color: "#e6edf3", background: "rgba(22,27,34,.85)",
    border: "1px solid #30363d", borderRadius: "999px", cursor: "pointer",
    fontFamily: "inherit", backdropFilter: "blur(6px)",
  });
  document.body.append(btn);

  function paint(paused) {
    btn.textContent = paused ? "▶ Resume detection" : "Pause detection";
    btn.style.background = paused ? "#f85149" : "rgba(22,27,34,.85)";
    btn.style.color = paused ? "#04121a" : "#e6edf3";
  }

  async function toggle() {
    try {
      const d = await (await fetch("/api/pause", { method: "POST" })).json();
      paint(d.paused);
    } catch { /* ignore */ }
  }

  btn.addEventListener("click", toggle);
  // Reflect current state on load.
  fetch("/api/pause").then(r => r.json()).then(d => paint(d.paused)).catch(() => {});
})();
