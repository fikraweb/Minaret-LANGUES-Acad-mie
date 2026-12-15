// Dropdowns share the document's native scroll and never lock the body.
const menu = document.querySelector("header .menu");
const nav = document.getElementById("nav");
const language = document.querySelector("header .language");

function setMenu(open) {
  menu.setAttribute("aria-expanded", String(open));
  nav.classList.toggle("open", open);
}

menu.addEventListener("click", () => {
  language.open = false;
  setMenu(!nav.classList.contains("open"));
});
language.addEventListener("toggle", () => {
  if (language.open) setMenu(false);
});

function dismissOutside(event) {
  if (!menu.contains(event.target) && !nav.contains(event.target))
    setMenu(false);
  if (!language.contains(event.target)) language.open = false;
}
document.addEventListener("click", dismissOutside);
document.addEventListener("focusin", dismissOutside);
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  if (language.open) {
    language.open = false;
    language.querySelector("summary").focus({ preventScroll: true });
  } else if (nav.classList.contains("open")) {
    setMenu(false);
    menu.focus({ preventScroll: true });
  }
});
function resetMenus() {
  language.open = false;
  setMenu(false);
}
window.addEventListener("pageshow", resetMenus);
matchMedia("(max-width: 960px)").addEventListener("change", resetMenus);
