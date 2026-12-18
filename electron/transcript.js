const message = document.getElementById('message');
const text = document.getElementById('text');
const copy = document.getElementById('copy');
const card = document.querySelector('.card');
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
let motion;
let dock = 'bottom';

window.yapper.onTranscript((event) => {
  dock = event.dock || 'bottom';
  card.style.transformOrigin = dock === 'left' ? 'left center' : dock === 'right' ? 'right center' : 'bottom center';
  const offset = dock === 'left' ? 'translateX(-12px)' : dock === 'right' ? 'translateX(12px)' : 'translateY(12px)';
  text.textContent = event.text || '';
  message.textContent = event.reason || 'Could not insert text. Full dictation copied.';
  copy.textContent = 'Copy';
  motion?.cancel();
  if (!reducedMotion.matches) motion = card.animate([{opacity:0,transform:`${offset} scale(.92)`},{opacity:1,transform:'translate(0, 0) scale(1)'}],{duration:180,easing:'cubic-bezier(.23,1,.32,1)'});
});
window.yapper.onCopied(() => { copy.textContent = 'Copied'; });
copy.addEventListener('click', () => window.yapper.copyTranscript());
document.getElementById('close').addEventListener('click', async () => {
  if (!reducedMotion.matches) {
    motion?.cancel();
    const offset = dock === 'left' ? 'translateX(-12px)' : dock === 'right' ? 'translateX(12px)' : 'translateY(12px)';
    motion = card.animate([{opacity:1,transform:'translate(0, 0) scale(1)'},{opacity:0,transform:`${offset} scale(.92)`}],{duration:150,easing:'ease-in',fill:'forwards'});
    try { await motion.finished; } catch { return; }
  }
  window.yapper.dismissTranscript();
});
