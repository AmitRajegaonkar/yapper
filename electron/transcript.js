const message = document.getElementById('message');
const text = document.getElementById('text');
const copy = document.getElementById('copy');
const card = document.querySelector('.card');
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
let motion;
let dock = 'bottom';
let dismissTimer;
let progressAnimation;
const progress = document.querySelector('.timer-progress');

window.yapper.onTranscript((event) => {
  clearTimeout(dismissTimer);
  progressAnimation?.cancel();
  progressAnimation = progress.animate([{strokeDashoffset:'100'}, {strokeDashoffset:'0'}],
    {duration:5000, easing:'linear', fill:'forwards'});
  dock = event.dock || 'bottom';
  card.style.transformOrigin = dock === 'left' ? 'left center' : dock === 'right' ? 'right center' : 'bottom center';
  const offset = dock === 'left' ? 'translateX(-12px)' : dock === 'right' ? 'translateX(12px)' : 'translateY(12px)';
  text.textContent = event.text || '';
  message.textContent = event.reason || 'Could not insert text. Full dictation copied.';
  copy.textContent = 'Copy';
  motion?.cancel();
  if (!reducedMotion.matches) motion = card.animate([{opacity:0,transform:`${offset} scale(.92)`},{opacity:1,transform:'translate(0, 0) scale(1)'}],{duration:180,easing:'cubic-bezier(.23,1,.32,1)'});
  dismissTimer = setTimeout(dismiss, 5000);
});
window.yapper.onCopied(() => { copy.textContent = 'Copied'; });
copy.addEventListener('click', () => {
  clearTimeout(dismissTimer);
  window.yapper.copyTranscript();
  window.yapper.dismissTranscript();
});
document.addEventListener('copy', () => {
  clearTimeout(dismissTimer);
  window.yapper.dismissTranscript();
});
async function dismiss() {
  clearTimeout(dismissTimer);
  if (!reducedMotion.matches) {
    motion?.cancel();
    const offset = dock === 'left' ? 'translateX(-12px)' : dock === 'right' ? 'translateX(12px)' : 'translateY(12px)';
    motion = card.animate([{opacity:1,transform:'translate(0, 0) scale(1)'},{opacity:0,transform:`${offset} scale(.92)`}],{duration:150,easing:'ease-in',fill:'forwards'});
    try { await motion.finished; } catch { return; }
  }
  window.yapper.dismissTranscript();
}
document.getElementById('close').addEventListener('click', dismiss);
