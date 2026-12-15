(() => {
  const form = document.getElementById('photo-form');
  const input = document.getElementById('photo');
  const error = document.getElementById('photo-error');
  const filename = document.getElementById('photo-filename');
  const preview = document.getElementById('photo-preview');
  const image = document.getElementById('photo-preview-image');
  const saved = image.getAttribute("src");
  const button = form.querySelector('button[type=submit]');
  // Use the same locked product view as the worksheet, without the model.
  async function renderReference() {
    const design = document.getElementById('inspection-design');
    if (!design || !window.SaduWeave) return null;
    const {recipe, colors} = JSON.parse(design.textContent);
    const frame = document.createElement('div');
    await window.SaduWeave.paint(frame, recipe, colors);
    const canvas = frame.querySelector('canvas');
    const ctx = canvas.getContext('2d');
    ctx.globalCompositeOperation = 'destination-over';
    ctx.fillStyle = '#fffaf2';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    return new Promise(resolve => canvas.toBlob(resolve, 'image/jpeg', .92));
  }
  const reference = renderReference().catch(() => null);
  let objectUrl;
  function showError(message) { error.textContent = message; error.hidden = false; input.setAttribute('aria-invalid', 'true'); }
  input.addEventListener('invalid', event => { event.preventDefault(); showError(form.dataset.empty); });
  input.addEventListener('change', () => {
    error.hidden = true;
    input.removeAttribute('aria-invalid');
    const file = input.files[0];
    filename.textContent = file ? file.name : '';
    if (!file) {
      if (saved) image.src = saved;
      else image.removeAttribute('src');
      preview.hidden = !saved;
      return;
    }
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
    form.setAttribute('aria-busy', 'true');
    const label = button.firstChild;
    const original = label.textContent;
    label.textContent = document.documentElement.lang === 'ar' ? 'جارٍ الحفظ…' : 'Saving…';
    try {
      const body = new FormData(form);
      const design = await Promise.race([reference, new Promise(resolve => setTimeout(resolve, 2000))]);
      if (design && design.size < 800 * 1024) body.set('design_preview', design, 'design.jpg');
      const response = await fetch(form.action, {method:'POST', body});
      if (response.ok && response.redirected && new URL(response.url).pathname !== new URL(form.action).pathname) {
        const destination = new URL(response.url);
        if (destination.pathname === new URL(form.action).pathname.replace(/\/photo$/, '')) {
          destination.hash = 'textile-inspection';
        }
        location.assign(destination);
        return;
      }
      const page = new DOMParser().parseFromString(await response.text(), 'text/html');
      showError(page.querySelector('#photo-error')?.textContent.trim() || form.dataset.failed);
    } catch { showError(form.dataset.failed); }
    finally {
      button.disabled = false;
      form.removeAttribute('aria-busy');
      label.textContent = original;
    }
  });
  window.addEventListener('pagehide', () => { if (objectUrl) URL.revokeObjectURL(objectUrl); });
})();
