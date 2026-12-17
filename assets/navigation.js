// Dropdowns share the document's native scroll and never lock the body.
const menu = document.querySelector("header .menu");
const nav = document.getElementById("nav");
const language = document.querySelector("header .language");

function setMenu(open) {
  menu.setAttribute("aria-expanded", String(open));
  nav.classList.toggle("open", open);
}

menu.addEventListener("click", (event) => {
  language.open = false;
  setMenu(!nav.classList.contains("open"));
  if (event.detail === 0 && nav.classList.contains("open"))
    nav.querySelector("a").focus();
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
const compact = matchMedia("(max-width: 1260px)");
compact.addEventListener("change", () => {
  if (!compact.matches) resetMenus();
});
nav.addEventListener("keydown", (event) => {
  if (!compact.matches || event.key !== "Tab") return;
  if (event.shiftKey && event.target === nav.firstElementChild) {
    event.preventDefault();
    setMenu(false);
    menu.focus();
  }
});

const backTop = document.querySelector(".back-top");
if (backTop) {
  function showBackTop() {
    backTop.hidden = scrollY < innerHeight;
  }
  window.addEventListener("scroll", showBackTop, { passive: true });
  window.addEventListener("resize", showBackTop);
  showBackTop();
  backTop.addEventListener("click", () => {
    document.querySelector("header .brand").focus({ preventScroll: true });
    window.scrollTo({top: 0, behavior: "instant"});
  });
}

const failed = document.querySelector(".careers .invalid input, .careers .invalid textarea");
if (failed) {
  failed.focus({ preventScroll: true });
  failed.scrollIntoView({ block: "center" });
}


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
