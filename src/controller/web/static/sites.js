// Saved-sites editor. Spoken name -> URL entries the WebCommandEngine uses for
// "go to <name>" voice navigation. Adds/removals persist to config/sites.json
// and update the live pipeline without a restart.
(function () {
  const modal = document.getElementById("sitesModal");
  const list = document.getElementById("siteList");
  const status = document.getElementById("siteStatus");
  const form = document.getElementById("siteAddForm");
  const nameInput = document.getElementById("siteName");
  const urlInput = document.getElementById("siteUrl");
  const openBtn = document.getElementById("openSites");
  const closeBtn = document.getElementById("closeSites");
  let lastFocus = null;

  const el = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  };

  function setStatus(text, kind) {
    status.className = "mapping-status mono" + (kind ? " " + kind : "");
    status.textContent = text;
  }

  function render(sites) {
    list.replaceChildren();
    if (!sites.length) {
      list.append(el("p", "muted mono", "no sites yet"));
      return;
    }
    for (const site of sites) {
      const row = el("div", "mapping-row");
      row.append(el("span", "mapping-name mono", site.name));
      row.append(el("span", "site-url mono", site.url));
      if (site.custom) {
        const del = el("button", "btn-ghost site-del", "Remove");
        del.type = "button";
        del.addEventListener("click", () => remove(site.name));
        row.append(del);
      } else {
        row.append(el("span", "site-tag mono", "built-in"));
      }
      list.append(row);
    }
  }

  async function load() {
    setStatus("Loading…");
    try {
      const response = await fetch("/api/sites");
      if (!response.ok) throw new Error("request failed");
      render((await response.json()).sites || []);
      setStatus("");
    } catch {
      setStatus("Couldn’t load sites.", "bad");
    }
  }

  async function add(event) {
    event.preventDefault();
    const name = nameInput.value.trim();
    const url = urlInput.value.trim();
    if (!name || !url) { setStatus("Name and URL are both required.", "bad"); return; }
    setStatus("Saving…");
    try {
      const response = await fetch("/api/sites", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({name, url}),
      });
      const result = await response.json();
      if (!response.ok || !result.ok) throw new Error(result.error || "save failed");
      nameInput.value = ""; urlInput.value = "";
      setStatus(`Added “${result.name}” → ${result.url}`, "ok");
      load();
    } catch (error) {
      setStatus(error.message, "bad");
    }
  }

  async function remove(name) {
    setStatus("Removing…");
    try {
      const response = await fetch(`/api/sites/${encodeURIComponent(name)}`, {method: "DELETE"});
      const result = await response.json();
      if (!response.ok || !result.ok) throw new Error(result.error || "remove failed");
      setStatus(`Removed “${name}”.`, "ok");
      load();
    } catch (error) {
      setStatus(error.message, "bad");
    }
  }

  function open() {
    lastFocus = document.activeElement;
    modal.hidden = false;
    document.body.classList.add("modal-open");
    requestAnimationFrame(() => modal.classList.add("show"));
    load();
  }
  function close() {
    modal.classList.remove("show");
    document.body.classList.remove("modal-open");
    setTimeout(() => { modal.hidden = true; }, 180);
    if (lastFocus) lastFocus.focus();
  }

  openBtn.addEventListener("click", open);
  closeBtn.addEventListener("click", close);
  form.addEventListener("submit", add);
  modal.addEventListener("click", event => { if (event.target === modal) close(); });
  addEventListener("keydown", event => {
    if (!modal.hidden && event.key === "Escape") close();
  });
})();
