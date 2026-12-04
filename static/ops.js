document.addEventListener('DOMContentLoaded', () => {
  const filters = document.querySelector('[data-queue-filters]');
  if (filters) {
    const buttons = [...filters.querySelectorAll('[data-queue-filter]')];
    const items = [...document.querySelectorAll('[data-queue-item]')];
    buttons.forEach(button => button.addEventListener('click', () => {
      const selected = button.dataset.queueFilter;
      buttons.forEach(item => item.setAttribute('aria-pressed', String(item === button)));
      items.forEach(item => { item.hidden = selected !== 'all' && item.dataset.queue !== selected; });
    }));
  }
  document.querySelectorAll('[data-print]').forEach(button => button.addEventListener('click', () => window.print()));
});
