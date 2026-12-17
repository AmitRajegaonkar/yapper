const message = document.getElementById('message');
const text = document.getElementById('text');
const copy = document.getElementById('copy');

window.yapper.onTranscript((event) => {
  text.textContent = event.text || '';
  message.textContent = event.reason || 'Could not insert text. Full dictation copied.';
  copy.textContent = 'Copy';
});
window.yapper.onCopied(() => { copy.textContent = 'Copied'; });
copy.addEventListener('click', () => window.yapper.copyTranscript());
document.getElementById('close').addEventListener('click', () => window.yapper.dismissTranscript());
