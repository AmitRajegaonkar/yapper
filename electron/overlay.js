const labels = {
  loading: 'Starting Yapper', idle: 'Ready to dictate', listening: 'Listening',
  processing: 'Transcribing', done: 'Dictation inserted', copied: 'Dictation copied',
  error: 'Yapper needs attention',
};

const soundEffects = {
  start: new Audio,
  end: new Audio('../assets/sound_effects/ui-pop-sound.mp3'),
  popup: new Audio('../assets/sound_effects/ui-sound.mp3'),
};
for (const audio of Object.values(soundEffects)) {
  audio.preload = 'auto';
  audio.volume = 0.7
}
window.yapper.onSound(name => {
  const audio = soundEffects[name];
  if (!audio) return;
  audio.currentTime = 0;
  audio.play().catch(error => console.warn('Could not play dictation sound:', error));
});

const bars = document.querySelectorAll('.wave i');
const pill = document.getElementById('bar');
window.yapper.onTutorialHighlight(active => document.body.classList.toggle('tutorial-highlight', active));
const heights = Array(bars.length).fill(2);
const targets = Array(bars.length).fill(2);
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
let animationFrame = 0;
function animateWave() {
  animationFrame = 0;
  let moving = false;
  bars.forEach((bar, index) => {
    const difference = targets[index] - heights[index];
    heights[index] += difference * 0.28;
    if (Math.abs(difference) < 0.08) heights[index] = targets[index];
    else moving = true;
    bar.style.transform = `scaleY(${(heights[index] / 10).toFixed(3)})`;
  });
  if (moving) animationFrame = requestAnimationFrame(animateWave);
}
function setWaveLevels(levels) {
  bars.forEach((bar, index) => {
    targets[index] = 2 + 8 * Math.max(0, Math.min(1, Number(levels[index]) || 0));
    if (reducedMotion.matches) {
      heights[index] = targets[index];
      bar.style.transform = `scaleY(${(heights[index] / 10).toFixed(3)})`;
    }
  });
  if (!reducedMotion.matches && !animationFrame) animationFrame = requestAnimationFrame(animateWave);
}
let dragging = false;
pill.addEventListener('pointerdown', event => {
  if (event.button !== 0) return;
  dragging = true;
  pill.setPointerCapture(event.pointerId);
  pill.classList.add('dragging');
  window.yapper.osdDrag('start');
});
pill.addEventListener('pointermove', () => { if (dragging) window.yapper.osdDrag('move'); });
function endDrag() {
  if (!dragging) return;
  dragging = false;
  pill.classList.remove('dragging');
  window.yapper.osdDrag('end');
}
pill.addEventListener('pointerup', endDrag);
pill.addEventListener('pointercancel', endDrag);
let decay;
function quiet() {
  setWaveLevels(Array(bars.length).fill(0));
}
window.yapper.onMeter(levels => {
  if (!document.getElementById('bar').classList.contains('listening')) return;
  setWaveLevels(levels);
  clearTimeout(decay);
  decay = setTimeout(quiet, 220);
});

function render(status) {
  const state = status.ready ? status.state : (status.state === 'error' ? 'error' : 'loading');
  const bar = document.getElementById('bar');
  document.body.classList.toggle('side', status.dock === 'left' || status.dock === 'right');
  document.body.classList.toggle('dock-left', status.dock === 'left');
  document.body.classList.toggle('dock-right', status.dock === 'right');
  bar.className = `bar ${state}${dragging ? ' dragging' : ''}`;
  if (state !== 'listening') quiet();
  const label = state === 'loading'
    ? `Loading ${status.language === 'hinglish' ? 'Hinglish' : 'English'} model. Please wait.`
    : labels[state] || labels.idle;
  bar.setAttribute('aria-label', label);
  bar.title = label;
  bar.setAttribute('aria-busy', String(state === 'loading'));
}

window.yapper.onStatus(render);
window.yapper.snapshot().then(render);
