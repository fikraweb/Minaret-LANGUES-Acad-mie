(() => {
  const section = document.querySelector(".ambassadors");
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
      frame.title = button.textContent.trim();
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
