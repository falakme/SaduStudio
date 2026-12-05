// Enhance native selects while retaining their form value and a no-JavaScript fallback.
document.querySelectorAll('select[data-custom-select]').forEach(select => {
  const menu = document.createElement('details');
  menu.className = 'select-menu';
  const summary = document.createElement('summary');
  summary.setAttribute('aria-label', select.labels?.[0]?.textContent.trim() || 'Choose an option');
  const text = document.createElement('span');
  const arrow = document.createElement('span');
  arrow.className = 'select-menu-arrow';
  arrow.setAttribute('aria-hidden', 'true');
  arrow.textContent = '⌄';
  summary.append(text, arrow);
  const options = document.createElement('div');
  options.className = 'select-menu-options';
  for (const option of select.options) {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = option.textContent;
    button.addEventListener('click', () => {
      select.value = option.value;
      select.dispatchEvent(new Event('change', {bubbles:true}));
      menu.open = false;
      summary.focus();
    });
    options.append(button);
  }
  function update() {
    text.textContent = select.selectedOptions[0]?.textContent || '';
    [...options.children].forEach((button, index) => {
      button.classList.toggle('selected', select.options[index].selected);
    });
  }
  select.addEventListener('change', update);
  menu.append(summary, options);
  select.insertAdjacentElement('afterend', menu);
  select.hidden = true;
  update();
  document.addEventListener('click', event => { if (!menu.contains(event.target)) menu.open = false; });
  menu.addEventListener('keydown', event => {
    if (event.key === 'Escape' && menu.open) { menu.open = false; summary.focus(); }
  });
});
