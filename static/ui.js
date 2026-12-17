document.addEventListener("click", (event) => {
  const close = event.target.closest("[data-close]");
  if (close) close.closest("dialog").close();
  if (event.target.closest("[data-print]")) window.print();
});

if ("IntersectionObserver" in window && matchMedia("(prefers-reduced-motion: no-preference)").matches) {
  const reveal = new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      entry.target.classList.add("in-view");
      reveal.unobserve(entry.target);
    }
  }, {rootMargin: "0px 0px 40px"});
  // Keep the product canvas and its background in the same compositing layer.
  document.querySelectorAll(`
    .heritage-image, .heritage-copy, .market-shop > header, .market-product-info,
    .market-story, .buyer-designs, .finished-photo, .weaver-section-title,
    .weaver-cashout, .record-section-heading
  `).forEach(section => reveal.observe(section));
}

(() => {
  const viewport = window.visualViewport;
  const root = document.documentElement;
  const nav = document.querySelector('.primary-nav');
  if (!nav) return;
  // A soft keyboard shrinks the visual viewport, unlike an external keyboard.
  function updateKeyboard() {
    const editing = document.activeElement?.matches('input, textarea, [contenteditable="true"]');
    root.classList.toggle('keyboard-open', editing && innerHeight - viewport.height > 120);
  }
  if (viewport) {
    viewport.addEventListener('resize', updateKeyboard);
    document.addEventListener('focusin', updateKeyboard);
    document.addEventListener('focusout', updateKeyboard);
  }
  if (document.querySelector('.page-story #heritage') && nav.querySelector('[href$="#heritage"]')) {
    const links = nav.querySelectorAll('a');
    function updateSection() {
      for (const link of links) {
        if (link.hash === (location.hash === '#heritage' ? '#heritage' : '#shop')) {
          link.setAttribute('aria-current', 'location');
        } else link.removeAttribute('aria-current');
      }
    }
    window.addEventListener('hashchange', updateSection);
    updateSection();
  }
})();
