(() => {
  const panel = document.querySelector('#textile-inspection');
  if (panel) {
    const target = panel.querySelector('.loom-reference');
    const {recipe, colors} = JSON.parse(document.getElementById('order-weave').textContent);
    const control = panel.querySelector('.comparison-zoom');
    const slider = control.querySelector('input');
    const photo = panel.querySelector('.loom-photo img');
    const caption = panel.querySelector('figcaption');
    window.SaduWeave.paint(target, recipe, colors, {label: caption.textContent}).then(() => {
      control.hidden = false;
      slider.addEventListener('input', () => {
        control.querySelector('output').value = slider.value + '×';
        for (const item of [target.querySelector('canvas'), photo]) {
          item.style.width = item.style.height = slider.value * 100 + '%';
          const frame = item.parentElement;
          frame.scrollLeft = (frame.scrollWidth - frame.clientWidth) / 2;
          frame.scrollTop = (frame.scrollHeight - frame.clientHeight) / 2;
        }
      });
    }).catch(() => { target.textContent = document.getElementById('order-preview').dataset.weaveError; });
  }
  if (panel?.dataset.poll) {
    let deadline = Date.now() + 70000;
    async function refresh() {
      try {
        const response = await fetch(panel.dataset.poll, {cache: 'no-store'});
        if (!response.ok || response.redirected) throw new Error();
        const page = new DOMParser().parseFromString(await response.text(), 'text/html');
        const report = page.getElementById('textile-inspection');
        if (report && report.dataset.version !== panel.dataset.version) {
          panel.querySelector('progress').hidden = true;
          panel.querySelector('[role=status]').textContent = document.documentElement.lang === 'ar'
            ? 'تغيّرت الصورة. أعيدي تحميل الصفحة لعرض آخر صورة.' : 'The photo changed. Reload to view the latest version.';
          return;
        }
        if (report && !report.dataset.poll) {
          // Keep alignment and keyboard focus while the findings arrive.
          for (const selector of ['.loom-compare', '.comparison-zoom']) {
            report.querySelector(selector).replaceWith(panel.querySelector(selector));
          }
          panel.replaceWith(report);
          return;
        }
      } catch { /* Brief connection losses should not interrupt the manual checks. */ }
      if (Date.now() < deadline) setTimeout(refresh, 2500);
      else {
        panel.querySelector('[role=status]').textContent = panel.dataset.timeout;
        panel.querySelector('progress').hidden = true;
        retry.hidden = false;
      }
    }
    const retry = panel.querySelector('[data-refresh]');
    const pending = panel.querySelector('[role=status]').textContent;
    retry.addEventListener('click', () => {
      panel.querySelector('progress').hidden = false;
      retry.hidden = true;
      panel.querySelector('[role=status]').textContent = pending;
      deadline = Date.now() + 70000;
      refresh();
    });
    setTimeout(refresh, 1500);
  }
  document.getElementById('inspect-design').addEventListener('click', () => {
    document.getElementById('design-detail').showModal();
  });
  const quote = document.getElementById('revise-price');
  if (quote) {
    const amount = quote.elements.namedItem('item');
    const formatter = new Intl.NumberFormat('en', {maximumFractionDigits: 2});
    const arabic = document.documentElement.lang === 'ar';
    const update = () => {
      const payout = Number(quote.dataset.payout) + amount.valueAsNumber * 100 - Number(quote.dataset.item);
      const value = formatter.format(payout / 100);
      quote.querySelector('output bdi').textContent = !amount.validity.valid || payout <= 0 ? '—'
        : arabic ? value + ' د.إ' : 'AED ' + value;
    };
    amount.addEventListener('input', update);
    update();
  }
  const form = document.getElementById('finish-form');
  if (!form) return;
  const progress = document.getElementById('finish-progress');
  if (progress) {
    const checks = [...form.querySelectorAll('input[type=checkbox][required]')];
    const update = () => {
      progress.value = checks.filter(check => check.checked).length + ' / ' + checks.length;
    };
    form.addEventListener('change', update);
    update();
  }
  form.addEventListener('submit', event => {
    if (form.dataset.photoAvailable === 'true') return;
    event.preventDefault();
    const error = document.getElementById('finish-photo-error');
    error.hidden = false;
    error.scrollIntoView({block: 'nearest'});
  });
})();
