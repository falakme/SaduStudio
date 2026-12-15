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

const roleMenu = document.querySelector('.role-menu');
if (roleMenu) {
  document.addEventListener('click', event => {
    if (!roleMenu.contains(event.target)) roleMenu.open = false;
  });
  roleMenu.addEventListener('keydown', event => {
    if (event.key === 'Escape') {
      roleMenu.open = false;
      roleMenu.querySelector('summary').focus();
    }
  });
}
