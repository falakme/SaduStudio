(() => {
  const form = document.getElementById('photo-form');
  const input = document.getElementById('photo');
  const error = document.getElementById('photo-error');
  const filename = document.getElementById('photo-filename');
  const preview = document.getElementById('photo-preview');
  const image = document.getElementById('photo-preview-image');
  const button = form.querySelector('button[type=submit]');
  let objectUrl;
  function showError(message) { error.textContent = message; error.hidden = false; input.setAttribute('aria-invalid', 'true'); }
  input.addEventListener('invalid', event => { event.preventDefault(); showError(form.dataset.empty); });
  input.addEventListener('change', () => {
    error.hidden = true;
    input.removeAttribute('aria-invalid');
    const file = input.files[0];
    filename.textContent = file ? file.name : '';
    if (!file) return;
    if (objectUrl) URL.revokeObjectURL(objectUrl);
    objectUrl = URL.createObjectURL(file);
    image.src = objectUrl;
    preview.hidden = false;
  });
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (!input.files.length) { showError(form.dataset.empty); return; }
    error.hidden = true;
    button.disabled = true;
    try {
      const response = await fetch(form.action, {method:'POST', body:new FormData(form)});
      if (response.ok && response.redirected && new URL(response.url).pathname !== new URL(form.action).pathname) {
        location.assign(response.url);
        return;
      }
      const body = new DOMParser().parseFromString(await response.text(), 'text/html');
      showError(body.querySelector('#photo-error')?.textContent.trim() || form.dataset.failed);
    } catch { showError(form.dataset.failed); }
    finally { button.disabled = false; }
  });
  window.addEventListener('pagehide', () => { if (objectUrl) URL.revokeObjectURL(objectUrl); });
})();
