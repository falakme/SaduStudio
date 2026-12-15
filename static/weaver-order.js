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
        retry.hidden = false;
      }
    }
    const retry = panel.querySelector('[data-refresh]');
    const pending = panel.querySelector('[role=status]').textContent;
    retry.addEventListener('click', () => {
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
