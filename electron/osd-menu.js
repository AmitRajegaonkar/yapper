const microphone = document.getElementById('microphone');
const language = document.getElementById('language');
const paste = document.getElementById('paste');
window.yapper.onOsdMenuData(data => {
  paste.disabled = !data.hasTranscript;
  const lastText = (data.lastText || '').replace(/\s+/gu, ' ').trim();
  document.getElementById('last-preview').textContent = lastText;
  paste.title = lastText || 'No saved dictations';
  const modelLabel = data.model === 'moonshine' ? 'Moonshine' :
    data.model === 'tiny' ? 'Whisper Tiny' : data.model === 'base' ? 'Whisper Base' : data.model || '';
  document.getElementById('language-model').textContent = `${data.language === 'hinglish' ? 'Hinglish' : 'English'} · ${modelLabel}`;
});
function setOpen(button, open) {
  button.classList.toggle('active', open);
  button.setAttribute('aria-expanded', String(open));
}
window.yapper.onOsdMicState(open => setOpen(microphone, open));
window.yapper.onOsdLanguageState(open => setOpen(language, open));
microphone.addEventListener('mouseenter', () => window.yapper.osdMenuAction('microphone-open'));
microphone.addEventListener('click', () => window.yapper.osdMenuAction('microphone-open'));
language.addEventListener('mouseenter', () => window.yapper.osdMenuAction('language-open'));
language.addEventListener('click', () => window.yapper.osdMenuAction('language-open'));
document.querySelectorAll('[data-action]').forEach(button => {
  button.addEventListener('mouseenter', () => {
    window.yapper.osdMenuAction('microphone-close');
    window.yapper.osdMenuAction('language-close');
  });
  button.addEventListener('click', () => window.yapper.osdMenuAction(button.dataset.action));
});
document.addEventListener('mouseenter', () => window.yapper.osdMenuPointer('enter'));
document.addEventListener('mouseleave', () => window.yapper.osdMenuPointer('leave'));
window.addEventListener('keydown', event => {
  if (event.key === 'Escape') window.yapper.osdMenuAction('dismiss');
});
requestAnimationFrame(() => requestAnimationFrame(() => document.body.classList.add('ready')));
