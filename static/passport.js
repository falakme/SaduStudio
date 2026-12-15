// Share only the public record path. Keep incidental query parameters private.
(() => {
  const button = document.querySelector('[data-copy-record]');
  if (!button) return;
  const result = document.getElementById('copy-result');
  const field = document.getElementById('public-address');
  button.hidden = false;
  button.addEventListener('click', async () => {
    const url = location.origin + location.pathname;
    try {
      await navigator.clipboard.writeText(url);
      result.textContent = result.dataset.success;
      field.hidden = true;
    } catch {
      result.textContent = result.dataset.error;
      field.value = url;
      field.hidden = false;
      field.select();
    }
  });
})();
