(() => {
  const panel = document.querySelector('#textile-inspection[data-poll]');
  if (panel) {
    const deadline = Date.now() + 70000;
    async function refresh() {
      try {
        const response = await fetch(panel.dataset.poll, {cache: 'no-store'});
        if (!response.ok || response.redirected) throw new Error();
        const page = new DOMParser().parseFromString(await response.text(), 'text/html');
        const report = page.getElementById('textile-inspection');
        if (report && !report.dataset.poll) {
          panel.replaceWith(report);
          return;
        }
      } catch { /* Brief connection losses should not interrupt the manual checks. */ }
      if (Date.now() < deadline) setTimeout(refresh, 2500);
      else panel.querySelector('[role=status]').textContent = panel.dataset.timeout;
    }
    setTimeout(refresh, 1500);
  }
  document.getElementById('inspect-design').addEventListener('click', () => {
    document.getElementById('design-detail').showModal();
  });
  const form = document.getElementById('finish-form');
  if (!form) return;
  form.addEventListener('submit', event => {
    if (form.dataset.photoAvailable === 'true') return;
    event.preventDefault();
    const error = document.getElementById('finish-photo-error');
    error.hidden = false;
    error.scrollIntoView({block: 'nearest'});
  });
})();
