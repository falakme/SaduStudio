(() => {
  const gallery = document.querySelector(".shop-gallery");
  const stage = gallery.querySelector(".gallery-stage");
  const bar = gallery.querySelector(".gallery-bar");
  const caption = bar.querySelector(".gallery-caption");
  const choice = caption.querySelector("a");
  const toggle = bar.querySelector(".gallery-toggle");
  const products = [...document.querySelectorAll("#collection .market-product")];
  const direction = document.dir === "rtl" ? -1 : 1;
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  const images = products.map((link, index) => {
    const source = link.querySelector(".study-photo");
    if (!source) {
      if (!index) stage.querySelector("img").remove();
      return null;
    }
    const image = index ? source.cloneNode() : stage.querySelector("img");
    if (index) {
      image.removeAttribute("class");
      stage.append(image);
    }
    const fallback = source.dataset.fallback;
    function recover() {
      if (fallback && !image.classList.contains("reference-photo")) {
        image.classList.add("reference-photo");
        image.src = fallback;
      } else image.remove();
      show(current);
    }
    image.addEventListener("error", recover);
    if (image.complete && !image.naturalWidth) queueMicrotask(recover);
    return image;
  });

  let current = 0;
  let paused = reduced.matches;
  let inView = true;
  let timer;
  let inspecting = false;

  function schedule() {
    clearTimeout(timer);
    if (paused || inspecting || document.hidden || !inView || bar.hidden || gallery.hidden) return;
    timer = setTimeout(() => show(current + 1), 6000);
  }

  function show(requested) {
    const available = images.map((image, i) => image?.isConnected ? i : -1).filter(i => i >= 0);
    gallery.hidden = !available.length;
    if (!available.length) return;
    const size = products.length;
    const step = requested < current ? -1 : 1;
    current = (requested + size) % size;
    while (!available.includes(current)) current = (current + size + step) % size;
    const count = available.length;
    const position = available.indexOf(current);
    const previous = available[(position + count - direction) % count];
    const next = available[(position + count + direction) % count];
    products.forEach((link, i) => {
      link.toggleAttribute("data-featured", i === current);
      const image = images[i];
      if (!image) return;
      // New edge previews fade into their slot without crossing the centre.
      image.toggleAttribute("data-entering", image.dataset.position === "outside" || !image.dataset.position);
      image.dataset.position = i === current ? "current" : i === previous ? "before" : i === next ? "after" : "outside";
      image.setAttribute("aria-hidden", String(i !== current));
    });
    const counter = caption.querySelector("bdi");
    counter.textContent = [position + 1, count].map(n => String(n).padStart(2, "0")).join(" / ");
    choice.href = products[current].getAttribute("href");
    choice.querySelector("span").textContent = products[current].querySelector("strong").textContent;
    bar.hidden = count === 1;
    schedule();
  }

  function pause(value) {
    paused = value;
    toggle.classList.toggle("paused", value);
    toggle.setAttribute("aria-label", value ? toggle.dataset.play : toggle.dataset.pause);
    caption.setAttribute("aria-live", value ? "polite" : "off");
    schedule();
  }

  function move(offset) {
    pause(true);
    show(current + offset);
  }

  toggle.addEventListener("click", () => pause(!paused));
  bar.querySelector(".gallery-prev").addEventListener("click", () => move(-1));
  bar.querySelector(".gallery-next").addEventListener("click", () => move(1));
  gallery.addEventListener("keydown", event => {
    if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
      event.preventDefault();
      move(event.key === "ArrowRight" ? direction : -direction);
    }
  });
  gallery.addEventListener("focusin", event => {
    if (event.target.matches(":focus-visible")) pause(true);
  });
  let start = null;
  stage.addEventListener("pointerdown", event => {
    start = event.isPrimary ? event.clientX : null;
    if (start !== null) stage.setPointerCapture(event.pointerId);
  });
  stage.addEventListener("pointerup", event => {
    if (start !== null && Math.abs(event.clientX - start) > 36)
      move(event.clientX < start ? direction : -direction);
    start = null;
  });
  stage.addEventListener("pointercancel", () => { start = null; });

  // Don't change the destination while a customer is about to select a piece.
  for (const link of [...products, choice]) {
    link.addEventListener("pointerenter", event => {
      if (event.pointerType === "mouse") {
        inspecting = true;
        schedule();
      }
    });
    link.addEventListener("pointerleave", () => { inspecting = false; schedule(); });
  }
  for (const [index, link] of products.entries()) {
    link.addEventListener("focusin", () => { pause(true); show(index); });
    link.addEventListener("pointerenter", event => {
      if (event.pointerType === "mouse") show(index);
    });
  }
  document.addEventListener("visibilitychange", schedule);
  reduced.addEventListener("change", () => pause(true));
  if ("IntersectionObserver" in window) {
    new IntersectionObserver(([entry]) => {
      inView = entry.isIntersecting;
      schedule();
    }).observe(stage);
  }
  show(current);
  pause(paused);
})();
