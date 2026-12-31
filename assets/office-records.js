(() => {
  function setup() {
    const closeCard = document.querySelector(".academy-close");
    if (closeCard) document.addEventListener("keydown", event => {
      if (event.key === "Escape" && !event.defaultPrevented && !document.querySelector("dialog[open], [aria-modal=true]:not([hidden])") && !event.target.closest("input,select,textarea,[contenteditable]")) closeCard.click();
    });
    const booking = document.querySelector("#booking-dialog");
    const openBooking = document.querySelector("[data-book-open]");
    if (booking && openBooking) {
      openBooking.addEventListener("click", () => {
        if (typeof booking.showModal === "function") booking.showModal();
        else booking.setAttribute("open", "");
      });
      booking.querySelector("[data-book-close]")?.addEventListener("click", () => {
        if (typeof booking.close === "function") booking.close();
        else booking.removeAttribute("open");
        openBooking.focus();
      });
      booking.addEventListener("close", () => openBooking.focus());
      booking.querySelector("form")?.addEventListener("submit", (event) => {
        event.target.querySelector("[type=submit]").disabled = true;
      });
    }
    const sidebar = document.getElementById("nav-sidebar");
    if (sidebar) {
      const ar = document.documentElement.dir === "rtl";
      for (const toggle of document.querySelectorAll('[x-on\\:click="sidebarToggle()"]')) {
        toggle.tabIndex = 0;
        toggle.setAttribute("role", "button");
        toggle.setAttribute("aria-controls", sidebar.id);
        toggle.setAttribute("aria-label", ar ? "فتح أو إغلاق القائمة" : "Afficher ou masquer le menu");
        toggle.addEventListener("keydown", event => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            toggle.click();
          }
        });
      }
    }
    const table = document.querySelector("#result_list");
    if (table) {
      const labels = Array.from(table.querySelectorAll("thead th"), th =>
        th.querySelector(".text")?.textContent.trim() || "");
      for (const row of table.querySelectorAll(".data-row")) {
        for (const cell of row.cells) cell.dataset.heading = labels[cell.cellIndex] || "";
      }
      table.classList.add("academy-list");
    }
    const selection = document.getElementById("office-selection");
    if (selection) {
      const all = selection.querySelector("#office-all");
      const submit = selection.querySelector("button");
      const boxes = [];
      for (const row of document.querySelectorAll("#result_list .data-row, .pupil-row")) {
        const action = row.querySelector("a.remove-request, a.roster-action, a.danger-link");
        const id = row.dataset.entry || action?.pathname.match(/\/(\d+)\/(?:delete|roster)\/$/)?.[1];
        if (!action || !id) continue;
        const cell = row.querySelector("th,td,.pupil-name");
        const box = document.createElement("input");
        box.type = "checkbox";
        box.className = "office-pick";
        box.name = "selected";
        box.value = id;
        box.setAttribute("form", selection.id);
        const label = document.documentElement.lang === "ar" ? "تحديد" : "Sélectionner";
        box.setAttribute("aria-label", label + " · " + cell.innerText.trim().slice(0, 90) + " #" + id);
        if (row.dataset.entry) {
          const wrap = document.createElement("div");
          wrap.className = "pick-name";
          cell.before(wrap);
          wrap.append(box, cell);
        } else cell.prepend(box);
        boxes.push(box);
      }
      function count() {
        const n = boxes.filter(box => box.checked).length;
        submit.disabled = !n;
        submit.querySelector("span").textContent = n;
        all.checked = n === boxes.length;
        all.indeterminate = n > 0 && n < boxes.length;
      }
      if (boxes.length) {
        selection.hidden = false;
        all.onchange = () => {
          boxes.forEach(box => { box.checked = all.checked; });
          count();
        };
        boxes.forEach(box => box.addEventListener("change", count));
        window.addEventListener("pageshow", count);
        count();
      }
    }
    const locationKey = location.pathname + location.search;
    const scrollKey = "academy.afterDelete";
    const container = table || document.querySelector(".family-summary");
    function scrollParents() {
      const nodes = [];
      for (let node = container?.parentElement; node; node = node.parentElement) {
        nodes.push(node);
      }
      return nodes;
    }
    try {
      const previous = JSON.parse(sessionStorage.getItem(scrollKey));
      sessionStorage.removeItem(scrollKey);
      if (previous?.url === locationKey && Date.now() - previous.time < 60000) {
        const restore = () => {
          scrollParents().forEach((node, index) => {
            const position = previous.parents[index];
            if (position) node.scrollTo(...position);
          });
          window.scrollTo(...previous.window);
        };
        window.addEventListener("pageshow", () => requestAnimationFrame(restore), {once: true});
      }
    } catch { /* Storage may be disabled in private browsing. */ }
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
      const origin = document.createElement("input");
      origin.type = "hidden";
      origin.name = "return_to";
      const destination = new URL(location.href);
      const page = Number(destination.searchParams.get("p"));
      if (page > 1 && table?.querySelectorAll(".data-row").length === 1) {
        destination.searchParams.set("p", page - 1);
      }
      origin.value = destination.pathname + destination.search;
      event.target.append(origin);
      try {
        sessionStorage.setItem(scrollKey, JSON.stringify({
          url: origin.value, time: Date.now(), window: [scrollX, scrollY],
          parents: scrollParents().map(node => [node.scrollLeft, node.scrollTop]),
        }));
      } catch { /* The server still restores the URL. */ }
    });
    let pending = false;
    document.addEventListener("click", async event => {
      const link = event.target.closest("a.roster-action, a.remove-request, a.deletelink, a[href*='/delete/']");
      if (!link || event.defaultPrevented || event.ctrlKey || event.metaKey || event.shiftKey ||
          link.origin !== location.origin || !link.pathname.endsWith("/delete/") && !link.pathname.endsWith("/roster/")) return;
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
