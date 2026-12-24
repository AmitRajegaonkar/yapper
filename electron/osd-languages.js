window.yapper.onOsdMenuData(data => {
  for (const button of document.querySelectorAll('[data-model]')) {
    const matches = data.model === button.dataset.model;
    button.classList.toggle('selected', matches);
    button.setAttribute('aria-checked', String(matches));
    button.disabled = !['idle', 'done', 'copied', 'error'].includes(data.state);
  }
});
document.querySelectorAll('[data-model]').forEach(button => {
  button.addEventListener('click', () => {
    const model = button.dataset.model;
    window.yapper.osdMenuAction('language-select', model === 'cohere-nano' ? 'english' : 'hinglish');
  });
});
document.addEventListener('mouseenter', () => window.yapper.osdMenuPointer('enter'));
document.addEventListener('mouseleave', () => window.yapper.osdMenuPointer('leave'));
window.addEventListener('keydown', event => {
  if (event.key === 'Escape') window.yapper.osdMenuAction('language-close');
});
