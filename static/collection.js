const trigger = document.querySelector('.film-link');
const film = document.querySelector('#film');
const stage = film?.querySelector('.film-stage');
if (film?.showModal) {
  trigger.addEventListener('click', event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    film.showModal();
    // An inert template makes no third-party requests before this gesture.
    stage.replaceChildren(film.querySelector('template').content.cloneNode(true));
  });
  film.addEventListener('click', event => {
    if (event.target === film) film.close();
  });
  film.addEventListener('close', () => {
    // Destroy the embedded browsing context, including any active playback.
    stage.replaceChildren();
    trigger.focus({preventScroll:true});
  });
}

const sectionLinks = document.querySelectorAll('.top nav a[href*="#"]');
function markSection() {
  const section = ['#heritage', '#craft-notes'].includes(location.hash) ? '#heritage' : null;
  for (const link of sectionLinks) {
    if (link.hash === section) link.setAttribute('aria-current', 'location');
    else link.removeAttribute('aria-current');
  }
}
markSection();
window.addEventListener('hashchange', markSection);

// Warm only public assets on intent. Never prefetch a session-bound Studio document.
const collection = document.querySelector('#collection');
const network = navigator.connection;
if (!network?.saveData && !['slow-2g', '2g'].includes(network?.effectiveType)) {
  const warmStudio = () => {
    const resources = document.querySelector('#studio-resources');
    if (!resources) return;
    document.head.append(resources.content);
    resources.remove();
  };
  for (const link of [collection, document.querySelector('.hero-paths .primary'), document.querySelector('.top a[href*="/studio"]')]) {
    link?.addEventListener('pointerenter', warmStudio, {once:true});
    link?.addEventListener('focusin', warmStudio, {once:true});
  }
}

for (const photo of collection.querySelectorAll('.study-photo')) {
  function recover() {
    if (photo.dataset.fallback) {
      photo.classList.add('reference-photo');
      photo.src = photo.dataset.fallback;
      delete photo.dataset.fallback;
    } else {
      // Keep the labelled link available even if both independent assets fail.
      photo.remove();
    }
  }
  photo.addEventListener('error', recover);
  if (photo.complete && !photo.naturalWidth) recover();
}
