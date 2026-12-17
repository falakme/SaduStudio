document.addEventListener('DOMContentLoaded', () => {
  const filters = document.querySelector('[data-queue-filters]');
  if (!filters) return;

  const list = document.querySelector('#queue-results');
  const search = filters.querySelector('input');
  const stage = filters.querySelector('#queue-stage');
  const sort = filters.querySelector('#queue-sort');
  const normalize = text => text.normalize('NFKC').toLowerCase().replace(/[َ-ْـ]/gu, '');
  const orders = Array.from(list.children, node => ({
    node,
    text: normalize(node.dataset.reference + ' ' + node.textContent),
    status: node.querySelector('.queue-status').textContent,
  }));

  function filterOrders() {
    const query = normalize(search.value.trim());
    let matches = 0;
    for (const {node, text} of orders) {
      const matchesStage = stage.value === 'exception'
        ? ['payment_failed', 'waitlisted', 'changes', 'handover_hold'].includes(node.dataset.state)
        : stage.value === 'all' || stage.value === node.dataset.queue;
      node.hidden = !matchesStage || !text.includes(query);
      if (!node.hidden) matches++;
    }
    document.querySelector('#queue-count').textContent = matches + ' / ' + orders.length;
    document.querySelector('#queue-empty').hidden = matches > 0;
  }

  function sortOrders() {
    const sorted = orders.slice();
    if (sort.value === 'old') sorted.reverse();
    if (sort.value === 'state') {
      const collator = new Intl.Collator(document.documentElement.lang);
      sorted.sort((a, b) => collator.compare(a.status, b.status));
    }
    for (const {node} of sorted) list.append(node);
  }

  search.addEventListener('input', filterOrders);
  stage.addEventListener('change', filterOrders);
  sort.addEventListener('change', sortOrders);
  filters.hidden = false;
  filterOrders();
  sortOrders();
});
