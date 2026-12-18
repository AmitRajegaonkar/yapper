window.yapper.onOsdMenuData(data => {
  for (const button of document.querySelectorAll('[data-language]')) {
    const matches = button.dataset.language === 'english' ? data.model === 'moonshine' : data.model === 'tiny';
    button.classList.toggle('selected', matches);
    button.setAttribute('aria-checked', String(matches));
  }
});
document.querySelectorAll('[data-language]').forEach(button => {
  button.addEventListener('click', () => window.yapper.osdMenuAction('language-select', button.dataset.language));
});
document.addEventListener('mouseenter', () => window.yapper.osdMenuPointer('enter'));
document.addEventListener('mouseleave', () => window.yapper.osdMenuPointer('leave'));
window.addEventListener('keydown', event => {
  if (event.key === 'Escape') window.yapper.osdMenuAction('language-close');
});
requestAnimationFrame(() => requestAnimationFrame(() => document.body.classList.add('ready')));
