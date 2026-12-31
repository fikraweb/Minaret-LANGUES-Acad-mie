(() => {
  const section = document.querySelector(".ambassadors");
  if (!section) return;
  const rail = section.querySelector("ol");
  const [prev, next] = section.querySelectorAll(".reel-controls button");
  const rtl = getComputedStyle(rail).direction === "rtl";
  const cards = [...rail.children];
  const progress = section.querySelector(".reel-progress");
  let queued = false;
  let targetOffset = null;
  let settleTimer;
  function settle() {
    clearTimeout(settleTimer);
    settleTimer = setTimeout(() => { targetOffset = null; }, 180);
  }
  function update() {
    queued = false;
    const offset = Math.abs(rail.scrollLeft);
    const extent = Math.max(0, rail.scrollWidth - rail.clientWidth);
    prev.setAttribute("aria-disabled", offset < 2);
    next.setAttribute("aria-disabled", offset >= extent - 2);
    const visible = Math.min(1, rail.clientWidth / Math.max(1, rail.scrollWidth));
    const fraction = extent > 0 ? Math.min(1, offset / extent) : 0;
    progress.style.setProperty("--reel-thumb-width", `${visible * 100}%`);
    progress.style.setProperty("--reel-thumb-offset", `${fraction * (1 - visible) * 100}%`);
    // Use the viewport geometry so RTL/LTR, manual swipes and arrow scrolling work identically.
    const bounds = rail.getBoundingClientRect();
    for (const card of cards) {
      const r = card.getBoundingClientRect();
      const overlap = Math.max(0, Math.min(bounds.right, r.right) - Math.max(bounds.left, r.left));
      card.classList.toggle("reel-inview", overlap >= r.width * .7);
    }
  }
  function requestUpdate() {
    if (!queued) {
      queued = true;
      requestAnimationFrame(update);
    }
  }
  function move(step) {
    if (cards.length < 2) return;
    const stride = Math.abs(cards[1].offsetLeft - cards[0].offsetLeft);
    const extent = Math.max(0, rail.scrollWidth - rail.clientWidth);
    if (!stride || !extent) return;
    // Accumulate rapid arrow clicks rather than using a stale mid-animation position.
    const offset = targetOffset ?? Math.abs(rail.scrollLeft);
    const index = step > 0 ? Math.floor((offset + 2) / stride) + 1 : Math.ceil((offset - 2) / stride) - 1;
    targetOffset = Math.min(extent, Math.max(0, index * stride));
    rail.scrollTo({ left: (rtl ? -1 : 1) * targetOffset });
    settle();
  }
  prev.hidden = next.hidden = false;
  prev.onclick = () => move(-1);
  next.onclick = () => move(1);
  rail.addEventListener("scroll", () => { requestUpdate(); settle(); }, { passive: true });
  rail.addEventListener("pointerdown", () => { targetOffset = null; }, { passive: true });
  rail.addEventListener("wheel", () => { targetOffset = null; }, { passive: true });
  rail.addEventListener("scrollend", () => { targetOffset = null; });
  new ResizeObserver(() => { targetOffset = null; requestUpdate(); }).observe(rail);
  section.addEventListener("keydown", (event) => {
    if (event.target.closest("dialog") || event.altKey || event.ctrlKey || event.metaKey) return;
    if (!["ArrowLeft", "ArrowRight"].includes(event.key)) return;
    event.preventDefault();
    const step = (event.key === "ArrowRight") !== rtl ? 1 : -1;
    const card = event.target.closest("li");
    if (!card) return move(step);
    const target = cards[cards.indexOf(card) + step];
    if (target) {
      target.querySelector(event.target.matches(".reel-link") ? ".reel-link" : ".reel-cover").focus({ preventScroll: true });
      target.scrollIntoView({ block: "nearest", inline: "nearest" });
    }
  });
  update();
  const dialog = section.querySelector("dialog");
  if (!dialog?.showModal) return;
  const fallback = dialog.querySelector(".reel-dialog-instagram");
  const closeButton = dialog.querySelector(".reel-dialog-close");
  const buttons = [...section.querySelectorAll("li button.reel-cover")];
  const stateKey = "minaretAmbassadorReel";
  let active = null;
  let backdropDown = false;
  let closeTimer;

  function isOutside(event) {
    const r = dialog.getBoundingClientRect();
    return event.target === dialog && (event.clientX < r.left || event.clientX > r.right ||
      event.clientY < r.top || event.clientY > r.bottom);
  }

  function showReel(button, push = true) {
    if (active || dialog.open) return;
    const link = button.nextElementSibling;
    const id = new URL(link.href).pathname.split("/")[2];
    const restoration = history.scrollRestoration;
    active = {
      button, id, x: window.scrollX, y: window.scrollY, railLeft: rail.scrollLeft,
      restoration, hasHistory: !push, closing: false,
      previousTop: document.body.style.getPropertyValue("--reel-page-top"),
      previousTopPriority: document.body.style.getPropertyPriority("--reel-page-top"),
    };
    if (push) {
      try {
        history.scrollRestoration = "manual";
        history.pushState({ ...(history.state || {}), [stateKey]: id }, "", location.href);
        active.hasHistory = true;
      } catch (_) { history.scrollRestoration = restoration; }
    } else {
      history.scrollRestoration = "manual";
    }

    // Fix the body at its current location so mobile browsers cannot scroll the
    // page under the modal. The embedded player remains independently scrollable.
    document.body.style.setProperty("--reel-page-top", `-${active.y}px`);
    document.documentElement.classList.add("reel-modal-open");
    document.body.classList.add("reel-modal-open");

    const frame = document.createElement("iframe");
    frame.title = button.getAttribute("aria-label");
    dialog.querySelector("strong").textContent = frame.title;
    fallback.href = link.href;
    frame.referrerPolicy = "no-referrer";
    frame.allow = "autoplay 'none'; fullscreen";
    frame.src = new URL("embed/", link.href).href;
    dialog.append(frame);
    dialog.showModal();
  }

  function finishClose() {
    if (!active) return;
    clearTimeout(closeTimer);
    const saved = active;
    active = null;
    backdropDown = false;
    if (dialog.open) dialog.close();
    dialog.querySelector("iframe")?.remove();
    document.documentElement.classList.remove("reel-modal-open");
    document.body.classList.remove("reel-modal-open");
    if (saved.previousTop) {
      document.body.style.setProperty("--reel-page-top", saved.previousTop, saved.previousTopPriority);
    } else document.body.style.removeProperty("--reel-page-top");

    // Stop any in-flight carousel animation; restore the exact page and rail
    // positions before focus returns to the original card.
    targetOffset = null;
    window.scrollTo({ left: saved.x, top: saved.y, behavior: "instant" });
    rail.scrollTo({ left: saved.railLeft, behavior: "instant" });
    saved.button.focus({ preventScroll: true });
    requestUpdate();
    history.scrollRestoration = saved.restoration;
  }

  function requestClose() {
    if (!active || active.closing) return;
    active.closing = true;
    if (active.hasHistory && history.state?.[stateKey] === active.id) {
      // Back consumes only the modal entry, leaving the page underneath intact.
      history.back();
      closeTimer = setTimeout(() => {
        if (!active) return;
        // A blocked History API must not trap a viewer in the player.
        if (history.state?.[stateKey] === active.id) {
          const nextState = { ...history.state };
          delete nextState[stateKey];
          history.replaceState(nextState, "", location.href);
        }
        finishClose();
      }, 700);
    } else finishClose();
  }

  closeButton.addEventListener("click", requestClose);
  dialog.addEventListener("cancel", event => { event.preventDefault(); requestClose(); });
  dialog.addEventListener("pointerdown", event => { backdropDown = isOutside(event); });
  dialog.addEventListener("click", event => {
    if (backdropDown && isOutside(event)) requestClose();
    backdropDown = false;
  });
  dialog.addEventListener("close", () => {
    // Defensive cleanup when a browser closes a dialog by another mechanism.
    if (active && !active.closing) requestClose();
  });
  window.addEventListener("popstate", event => {
    const id = event.state?.[stateKey];
    if (active) {
      if (id !== active.id) finishClose();
      return;
    }
    // Forward can reopen the same Reel without creating another history entry.
    if (id) {
      const button = buttons.find(b => new URL(b.nextElementSibling.href).pathname.split("/")[2] === id);
      if (button) showReel(button, false);
    }
  });
  buttons.forEach(button => {
    button.hidden = false;
    button.addEventListener("click", () => showReel(button));
  });
})();
