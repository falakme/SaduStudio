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

  function show(target, pixels) {
    const display = document.createElement("canvas");
    display.width = pixels.width;
    display.height = pixels.height;
    const context = display.getContext("2d");
    context.putImageData(pixels, 0, 0);
    if (context.isContextLost?.()) throw new Error("Thumbnail context lost");
    // Browsers can reclaim backing stores while a mobile tab is hidden.
    // A restored 2D context is empty. Repaint only the affected row.
    display.addEventListener("contextrestored", () => {
      target.replaceChildren();
      if (observer) observer.observe(target);
      else prepare(target);
    }, {once:true});
    target.classList.remove("unavailable");
    target.replaceChildren(display);
  }

  async function render(target) {
    const key = target.dataset.textile;
    let source = cache.get(key);
    if (!source) {
      const frame = document.createElement("span");
      await SaduWeave.paint(frame, JSON.parse(key), colors, {
        thumbnail: true, viewport: {width: 100, height: 126}
      });
      // Keep CPU pixels instead of a second live canvas per recipe. A lost
      // context would otherwise silently propagate a blank to duplicate rows.
      const canvas = frame.querySelector("canvas");
      const {width, height} = canvas;
      source = canvas.getContext("2d").getImageData(0, 0, width, height);
      canvas.width = 0;
      // All four product silhouettes cross the centre of the product view.
      if (!source.data[4 * ((height >> 1) * width + (width >> 1)) + 3]) {
        throw new Error("Empty textile projection");
      }
      if (cache.size >= 24) cache.delete(cache.keys().next().value);
      cache.set(key, source);
    }
    show(target, source);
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
  const rows = document.querySelectorAll(".textile-thumb[data-textile]");
  for (const target of rows) observer ? observer.observe(target) : prepare(target);
  window.addEventListener("online", () => {
    for (const target of rows) {
      if (!target.classList.contains("unavailable")) continue;
      observer?.unobserve(target);
      observer ? observer.observe(target) : prepare(target);
    }
  });
})();
