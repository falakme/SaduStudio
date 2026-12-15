const toggle = document.querySelector('#sample-mode');
const collection = document.querySelector('#collection');
// Keep warp maps, reference images and canvas work off the editorial path.
function prepareSamples() {
  if (!collection.querySelector('template')) return;
  for (const template of collection.querySelectorAll('template')) {
    template.replaceWith(template.content);
  }
  collection.querySelectorAll('.product-media-frame > img').forEach(watchMedia);
  const renderer = document.createElement('script');
  renderer.src = toggle.dataset.renderer;
  document.head.append(renderer);
}
toggle.hidden = false;
toggle.addEventListener('click', () => {
  prepareSamples();
  toggle.setAttribute('aria-pressed', String(collection.classList.toggle('samples')));
});

const trigger = document.querySelector('.film-link');
const film = document.querySelector('#film');
const stage = film.querySelector('.film-stage');
if (film.showModal) {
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
  const section = ['#heritage', '#craft-notes'].includes(location.hash) ? '#heritage' : '#shop';
  for (const link of sectionLinks) {
    if (link.hash === section) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  }
}
markSection();
window.addEventListener('hashchange', markSection);

function recoverPhoto(photo) {
  prepareSamples();
  photo.remove();
}
for (const photo of collection.querySelectorAll('.study-photo')) {
  if (photo.complete && !photo.naturalWidth) recoverPhoto(photo);
  else photo.addEventListener('error', () => recoverPhoto(photo), {once:true});
}
