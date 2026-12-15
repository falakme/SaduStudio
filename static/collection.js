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
const player = film.querySelector('video');
if (film.showModal) {
  trigger.addEventListener('click', event => {
    event.preventDefault();
    film.showModal();
    player.src = trigger.href;
    player.play().catch(() => { /* Native controls remain available. */ });
  });
  film.addEventListener('close', () => {
    player.pause();
    player.removeAttribute('src');
    player.load();
    trigger.focus({preventScroll:true});
  });
}

function recoverPhoto(photo) {
  prepareSamples();
  photo.remove();
}
for (const photo of collection.querySelectorAll('.study-photo')) {
  if (photo.complete && !photo.naturalWidth) recoverPhoto(photo);
  else photo.addEventListener('error', () => recoverPhoto(photo), {once:true});
}
