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
  const progress = document.getElementById('photo-progress');
  const status = document.getElementById('photo-status');
  const manual = form.elements.manual_only;
  const arabic = document.documentElement.lang === 'ar';
  // XHR exposes upload progress. The server always validates and re-encodes the image.
  function upload(body) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open('POST', form.action);
      xhr.timeout = 90000;
      xhr.upload.onprogress = event => {
        if (!event.lengthComputable) return;
        progress.value = Math.floor(event.loaded / event.total * 100);
        status.textContent = arabic ? 'جارٍ الرفع ' + progress.value + '٪' : 'Uploading ' + progress.value + '%';
      };
      xhr.upload.onload = () => {
        progress.removeAttribute('value');
        status.textContent = arabic ? 'جارٍ حفظ الصورة…' : 'Saving photograph…';
      };
      xhr.onload = () => resolve(xhr);
      xhr.onerror = xhr.ontimeout = xhr.onabort = reject;
      xhr.send(body);
    });
  }
  let objectUrl;
  function showError(message) { error.textContent = message; error.hidden = false; input.setAttribute('aria-invalid', 'true'); }
  input.addEventListener('invalid', event => { event.preventDefault(); showError(form.dataset.empty); });
  input.addEventListener('change', () => {
    error.hidden = true;
    input.removeAttribute('aria-invalid');
    const file = input.files[0];
    filename.textContent = file ? file.name : '';
    if (objectUrl) URL.revokeObjectURL(objectUrl);
    if (!file || file.size > 4 * 1024 * 1024) {
      if (saved) image.src = saved;
      else image.removeAttribute('src');
      preview.hidden = !saved;
      if (file) {
        input.value = '';
        showError(arabic ? 'اختاري صورة حتى ٤ ميغابايت.' : 'Choose an image up to 4 MB.');
      }
      return;
    }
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
    progress.hidden = false;
    progress.removeAttribute('value');
    status.textContent = arabic ? 'جارٍ تجهيز الصورة…' : 'Preparing photograph…';
    try {
      const body = new FormData(form);
      input.disabled = true;
      if (manual) manual.disabled = true;
      if (manual && !manual.checked) {
        const design = await Promise.race([renderReference().catch(() => null),
          new Promise(resolve => setTimeout(resolve, 2000))]);
        if (design && design.size < 800 * 1024) body.set('design_preview', design, 'design.jpg');
      }
      const response = await upload(body);
      const destination = new URL(response.responseURL);
      if (response.status === 200 && destination.origin === location.origin &&
          destination.pathname === new URL(form.action).pathname.replace(/\/photo$/, '')) {
        destination.hash = 'textile-inspection';
        location.assign(destination);
        return;
      }
      const page = new DOMParser().parseFromString(response.responseText, 'text/html');
      showError(page.querySelector('#photo-error')?.textContent.trim() || form.dataset.failed);
    } catch { showError(form.dataset.failed); }
    finally {
      button.disabled = input.disabled = false;
      if (manual) manual.disabled = false;
      progress.hidden = true;
      status.textContent = '';
      form.removeAttribute('aria-busy');
    }
  });
  window.addEventListener('pagehide', () => { if (objectUrl) URL.revokeObjectURL(objectUrl); });
})();
