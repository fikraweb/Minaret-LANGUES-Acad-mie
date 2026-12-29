(() => {
  const widget = document.getElementById("feedback-check");
  const form = widget.closest("form");
  const field = form.elements.namedItem("cf-turnstile-response");
  const send = form.querySelector('button[type="submit"]');
  const status = form.querySelector(".check-help [role=status]");
  const retry = form.querySelector(".check-help button");
  const labels = widget.dataset;
  let id, timer, expires = 0, sending = false;

  function clear(message, failed = false) {
    clearTimeout(timer);
    expires = 0;
    field.value = "";
    send.disabled = true;
    status.textContent = message;
    retry.hidden = !failed;
  }

  function fail() {
    clear(labels.error, true);
    return true;
  }

  function refresh() {
    if (sending) return;
    clear(labels.refresh);
    try {
      window.turnstile.reset(id);
    } catch {
      fail();
    }
  }

  function ready(token) {
    if (sending) return;
    if (typeof token !== "string" || !token.trim() || token.length > 2048) return fail();
    clear(labels.ready);
    field.value = token;
    send.disabled = false;
    // Renew before the five-minute limit, including after a suspended tab resumes.
    expires = Date.now() + 270000;
    timer = setTimeout(refresh, 270000);
  }

  function start() {
    clear(labels.wait);
    if (!window.turnstile) {
      const script = document.createElement("script");
      script.src = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
      script.onerror = fail;
      script.onload = () => window.turnstile ? start() : fail();
      document.head.append(script);
      return;
    }
    try {
      if (id !== undefined) return window.turnstile.reset(id);
      id = window.turnstile.render(widget, {
        sitekey: labels.sitekey, action: labels.action, language: labels.language,
        size: widget.clientWidth < 300 ? "compact" : "flexible",
        "response-field": false, "refresh-expired": "manual", "refresh-timeout": "manual",
        callback: ready, "expired-callback": refresh, "timeout-callback": refresh,
        "error-callback": fail, "unsupported-callback": fail,
      });
    } catch {
      fail();
    }
  }

  retry.addEventListener("click", start);
  form.addEventListener("submit", (event) => {
    if (sending || !field.value || Date.now() >= expires) {
      event.preventDefault();
      if (!sending && expires) refresh();
      return;
    }
    sending = true;
    send.disabled = true;
    clearTimeout(timer);
  });
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) {
      sending = false;
      start();
    }
  });
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && expires && Date.now() >= expires) refresh();
  });
  start();
})();
