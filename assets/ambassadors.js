(() => {
  const section = document.querySelector(".ambassadors");
  const rail = section.querySelector("ol");
  const [prev, next] = section.querySelectorAll(".reel-controls button");
  const rtl = getComputedStyle(rail).direction === "rtl";
  const cards = [...rail.children];
  function update() {
    const offset = Math.abs(rail.scrollLeft);
    prev.setAttribute("aria-disabled", offset < 2);
    next.setAttribute("aria-disabled", offset + rail.clientWidth >= rail.scrollWidth - 2);
  }
  function move(step) {
    const stride = Math.abs(cards[1].offsetLeft - cards[0].offsetLeft);
    const offset = Math.abs(rail.scrollLeft);
    const index = step > 0 ? Math.floor((offset + 2) / stride) + 1 : Math.ceil((offset - 2) / stride) - 1;
    rail.scrollTo({ left: (rtl ? -1 : 1) * Math.max(0, index) * stride });
  }
  prev.hidden = next.hidden = false;
  prev.onclick = () => move(-1);
  next.onclick = () => move(1);
  rail.addEventListener("scroll", update, { passive: true });
  new ResizeObserver(update).observe(rail);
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
  if (!dialog.showModal) return;
  const fallback = dialog.querySelector("a");
  dialog.querySelector("button").onclick = () => dialog.close();
  dialog.addEventListener("close", () => dialog.querySelector("iframe")?.remove());
  section.querySelectorAll("li button").forEach((button) => {
    button.hidden = false;
    button.onclick = () => {
      const link = button.nextElementSibling;
      const frame = document.createElement("iframe");
      frame.title = button.querySelector("span").textContent.trim();
      dialog.querySelector("strong").textContent = frame.title;
      fallback.href = link.href;
      frame.referrerPolicy = "no-referrer";
      frame.allow = "autoplay 'none'; fullscreen";
      frame.src = new URL("embed/", link.href).href;
      fallback.before(frame);
      dialog.showModal();
    };
  });
})();
