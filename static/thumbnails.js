// Share the product projection and decoded warp maps with the full preview.
// Queue only nearby rows and yield between projections so long lists stay usable.
(() => {
  const colors = JSON.parse(document.getElementById("thumbnail-colors").textContent);
  const pending = new Set();
  const cache = new Map();
  let working = false;

  async function render(target) {
    const key = target.dataset.textile;
    let source = cache.get(key);
    if (!source) {
      const frame = document.createElement("span");
      await SaduWeave.paint(frame, JSON.parse(key), colors, {
        thumbnail: true, viewport: {width: 100, height: 126}
      });
      source = frame.querySelector("canvas");
      if (cache.size >= 24) cache.delete(cache.keys().next().value);
      cache.set(key, source);
    }
    const display = document.createElement("canvas");
    display.width = source.width;
    display.height = source.height;
    display.getContext("2d").drawImage(source, 0, 0);
    target.replaceChildren(display);
  }

  function schedule() {
    if (working || !pending.size) return;
    working = true;
    requestAnimationFrame(async () => {
      const target = pending.values().next().value;
      if (target) {
        pending.delete(target);
        observer.unobserve(target);
        try {
          await render(target);
        } catch {
          // A failed image request must never substitute a different design.
          target.textContent = target.dataset.label;
          target.classList.add("unavailable");
        }
      }
      working = false;
      schedule();
    });
  }

  const observer = new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (entry.isIntersecting) pending.add(entry.target);
      else pending.delete(entry.target);
    }
    schedule();
  }, {rootMargin: "220px 0px"});
  document.querySelectorAll("[data-textile]").forEach(target => observer.observe(target));
})();
