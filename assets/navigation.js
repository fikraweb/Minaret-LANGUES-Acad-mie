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
      // Reel cards already have their own carousel animation; avoid a second,
      // unrelated reveal transform while the user is navigating horizontally.
      if (element.closest(".ambassadors ol")) return;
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

const headBar = document.querySelector("header");
const line = headBar.querySelector(".reading-line");
const hero = document.querySelector(".hero");
const motion = matchMedia("(prefers-reduced-motion: no-preference)");
let scheduled = false;
function updatePage() {
  scheduled = false;
  if (document.documentElement.classList.contains("reel-modal-open")) return;
  const max = document.documentElement.scrollHeight - innerHeight;
  const progress = max > 0 ? Math.min(1, Math.max(0, scrollY / max)) : 0;
  headBar.classList.toggle("compact", scrollY > 9);
  if (line) line.style.transform = "scaleX(" + progress + ")";
  if (hero && motion.matches && innerWidth > 760) {
    const depth = Math.min(1, Math.max(0, scrollY / hero.offsetHeight));
    hero.style.setProperty("--drift", depth * 1.9 + "%");
    hero.style.setProperty("--lift", depth * -26 + "px");
  }
}
function queuePage() {
  if (!scheduled) requestAnimationFrame(updatePage);
  scheduled = true;
}
window.addEventListener("scroll", queuePage, { passive: true });
window.addEventListener("resize", queuePage);
window.addEventListener("pageshow", queuePage);
if ("ResizeObserver" in window) new ResizeObserver(queuePage).observe(document.body);
updatePage();

const finePointer = matchMedia("(hover:hover) and (pointer:fine)");
document.querySelectorAll(".card.course").forEach(card => {
  card.addEventListener("pointermove", event => {
    if (!motion.matches || !finePointer.matches) return;
    const box = card.getBoundingClientRect();
    card.style.setProperty("--ry", 9 * ((event.clientX - box.left) / box.width - .5) + "deg");
    card.style.setProperty("--rx", 9 * (.5 - (event.clientY - box.top) / box.height) + "deg");
  });
  card.addEventListener("pointerleave", () => {
    card.style.removeProperty("--rx");
    card.style.removeProperty("--ry");
  });
});

if ("IntersectionObserver" in window) {
  if (hero) new IntersectionObserver(([entry]) => {
    document.body.classList.toggle("hero-visible", entry.isIntersecting);
  }).observe(hero);
  const end = document.querySelector("#contact") || document.querySelector("footer");
  if (end) new IntersectionObserver(([entry]) => {
    document.body.classList.toggle("at-contact", entry.isIntersecting);
  }).observe(end);
  const counters = new IntersectionObserver((entries, observer) => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      const element = entry.target;
      observer.unobserve(element);
      const total = Number(element.dataset.count);
      const start = performance.now();
      const format = new Intl.NumberFormat(document.documentElement.lang);
      function count(now) {
        const t = motion.matches ? Math.min(1, Math.max(0, (now - start) / 1100)) : 1;
        element.textContent = format.format(Math.round(total * (1 - (1 - t) ** 3)));
        if (t < 1) requestAnimationFrame(count);
      }
      requestAnimationFrame(count);
    }
  });
  document.querySelectorAll("[data-count]").forEach(el => counters.observe(el));
}
