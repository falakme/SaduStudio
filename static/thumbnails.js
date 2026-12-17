// Fetch only the artwork for nearby rows. A slow product cannot stall the list.
// Keep personalized pixels in this document only, never in a shared HTTP cache.
(() => {
  const colors = JSON.parse(document.getElementById("thumbnail-colors").textContent);
  const cache = new Map();
  const nearby = new Set();
  const ready = new Set();
  let scheduled = false;

  function unavailable(target) {
    target.textContent = target.dataset.label;
    target.classList.add("unavailable");
  }

  async function render(target) {
    const key = target.dataset.textile;
    let source = cache.get(key);
    if (!source) {
      const frame = document.createElement("span");
      await SaduWeave.paint(frame, JSON.parse(key), colors, {
        thumbnail: true, viewport: {width: 100, height: 126}
      });
      source = frame.querySelector("canvas");
      if (cache.size >= 24) {
        const oldest = cache.keys().next().value;
        cache.get(oldest).width = 0;
        cache.delete(oldest);
      }
      cache.set(key, source);
    }
    const display = document.createElement("canvas");
    display.width = source.width;
    display.height = source.height;
    display.getContext("2d").drawImage(source, 0, 0);
    target.replaceChildren(display);
  }

  function schedule() {
    if (scheduled || !ready.size) return;
    scheduled = true;
    requestAnimationFrame(async () => {
      const target = ready.values().next().value;
      if (target) {
        ready.delete(target);
        nearby.delete(target);
        observer?.unobserve(target);
        try { await render(target); } catch { unavailable(target); }
      }
      scheduled = false;
      schedule();
    });
  }

  async function prepare(target) {
    if (nearby.has(target) || target.querySelector("canvas")) return;
    nearby.add(target);
    try {
      const recipe = JSON.parse(target.dataset.textile);
      await SaduWeave.thumbnailArtwork(recipe.product || "bookmark");
      if (nearby.has(target)) {
        ready.add(target);
        schedule();
      }
    } catch {
      nearby.delete(target);
      unavailable(target);
    }
  }

  const observer = window.IntersectionObserver && new IntersectionObserver(entries => {
    for (const {target, isIntersecting} of entries) {
      if (isIntersecting) prepare(target);
      else {
        nearby.delete(target);
        ready.delete(target);
      }
    }
  }, {rootMargin: "220px 0px"});
  const rows = document.querySelectorAll("[data-textile]");
  for (const target of rows) observer ? observer.observe(target) : prepare(target);
  window.addEventListener("online", () => {
    for (const target of rows) {
      if (!target.classList.contains("unavailable")) continue;
      target.classList.remove("unavailable");
      observer?.unobserve(target);
      observer ? observer.observe(target) : prepare(target);
    }
  });
})();
