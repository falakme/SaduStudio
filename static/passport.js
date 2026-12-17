// Share the public path only. Drop incidental parameters and private fragments.
(() => {
  const button = document.querySelector('[data-copy-record]');
  const share = document.querySelector('[data-share-record]');
  const result = document.getElementById('copy-result');
  const field = document.getElementById('public-address');
  const url = location.origin + location.pathname;
  function revealURL() {
    result.textContent = result.dataset.error;
    field.value = url;
    field.hidden = false;
    field.select();
  }
  button.hidden = false;
  button.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(url);
      result.textContent = result.dataset.success;
      field.hidden = true;
    } catch {
      revealURL();
    }
  });
  if (navigator.share) {
    share.hidden = false;
    share.addEventListener('click', async () => {
      try { await navigator.share({title:document.title, url}); }
      catch (error) { if (error.name !== 'AbortError') revealURL(); }
    });
  }
})();
