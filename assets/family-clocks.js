(() => {
  function start() {
    const zones = new Map();
    for (const node of document.querySelectorAll("[data-family-zone]")) {
      const timeZone = node.dataset.familyZone;
      if (!zones.has(timeZone)) {
        try {
          const clock = new Intl.DateTimeFormat("en-GB", {
            timeZone, hourCycle: "h23", hour: "2-digit", minute: "2-digit",
            timeZoneName: "longOffset",
          });
          zones.set(timeZone, { clock, nodes: [] });
        } catch {
          // Keep the server's local time if this browser lacks the zone.
          continue;
        }
      }
      zones.get(timeZone).nodes.push(node);
    }
    if (!zones.size) return;
    let timer;
    function refresh() {
      clearTimeout(timer);
      if (document.hidden) return;
      const now = new Date();
      for (const { clock, nodes } of zones.values()) {
        const parts = Object.fromEntries(clock.formatToParts(now).map(p => [p.type, p.value]));
        const offset = parts.timeZoneName === "GMT" ? "GMT+00:00" : parts.timeZoneName;
        for (const node of nodes) node.textContent = `${parts.hour}:${parts.minute} · ${offset}`;
      }
      timer = setTimeout(refresh, 60000 - now.getTime() % 60000);
    }
    document.addEventListener("visibilitychange", refresh);
    refresh();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
