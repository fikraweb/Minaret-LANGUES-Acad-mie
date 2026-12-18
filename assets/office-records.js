(() => {
  function setup() {
    const table = document.querySelector("#result_list");
    if (table) {
      const labels = Array.from(table.querySelectorAll("thead th"), th =>
        th.querySelector(".text")?.textContent.trim() || "");
      for (const row of table.querySelectorAll(".data-row")) {
        for (const cell of row.cells) cell.dataset.heading = labels[cell.cellIndex] || "";
      }
      table.classList.add("academy-list");
    }
    if (!window.HTMLDialogElement) return;
    const dialog = document.createElement("dialog");
    dialog.className = "record-dialog";
    dialog.setAttribute("aria-labelledby", "confirm-heading");
    dialog.setAttribute("aria-describedby", "confirm-info");
    document.body.append(dialog);
    dialog.addEventListener("click", event => {
      if (event.target.closest("[data-dismiss]") || event.target === dialog) {
        event.preventDefault();
        dialog.close();
      }
    });
    dialog.addEventListener("submit", event => {
      event.target.querySelector("button").disabled = true;
    });
    let pending = false;
    document.addEventListener("click", async event => {
      const link = event.target.closest("a.remove-request, a.deletelink, a[href*='/delete/']");
      if (!link || event.defaultPrevented || event.ctrlKey || event.metaKey || event.shiftKey ||
          link.origin !== location.origin || !link.pathname.endsWith("/delete/")) return;
      event.preventDefault();
      if (pending || dialog.open) return;
      pending = true;
      link.setAttribute("aria-busy", "true");
      try {
        const response = await fetch(link.href, {mode: "same-origin", signal: AbortSignal.timeout(8000)});
        if (!response.ok || response.redirected) throw Error();
        const doc = new DOMParser().parseFromString(await response.text(), "text/html");
        const panel = doc.querySelector(".record-confirm");
        if (!panel) throw Error();
        panel.querySelector("form").action = link.href;
        dialog.replaceChildren(panel);
        dialog.showModal();
        dialog.querySelector("[data-dismiss]").focus();
      } catch {
        location.assign(link.href);
      } finally {
        pending = false;
        link.removeAttribute("aria-busy");
      }
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", setup);
  else setup();
})();
