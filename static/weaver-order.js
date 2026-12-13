(() => {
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
    error.scrollIntoView({behavior: 'smooth', block: 'nearest'});
  });
})();
