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

// Reveal each section once. All content remains visible without JavaScript.
if (
  "IntersectionObserver" in window &&
  matchMedia("(prefers-reduced-motion: no-preference)").matches
) {
  const reveals = new IntersectionObserver(
    (entries, observer) => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        const element = entry.target;
        observer.unobserve(element);
        element.classList.add(
          element.matches(".socials") ? "in-view" : "arrive",
        );
      }
    },
    { rootMargin: "90px 0px" },
  );
  document
    .querySelectorAll(
      "section:not(.wizard) h2, .grid > .card, main ol > li, .overview ~ p, .overview ~ h3, .study-info article, .faq h3, #contact h1, .curriculum li, .socials, .story-card",
    )
    .forEach((element) => {
      if (element.matches(".card, li, article")) {
        const index = Array.from(element.parentElement.children).indexOf(
          element,
        );
        const delay = element.matches(".journey li")
          ? index * 55
          : (index % 4) * 35;
        element.style.setProperty("--delay", Math.min(delay, 275) + "ms");
      }
      reveals.observe(element);
    });
}
