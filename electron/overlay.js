const labels = {
  loading: 'Starting Yapper', idle: 'Ready to dictate', listening: 'Listening',
  processing: 'Transcribing', done: 'Dictation inserted', copied: 'Dictation copied',
  error: 'Yapper needs attention',
};

const bars = document.querySelectorAll('.wave i');
let decay;
function quiet() {
  bars.forEach(bar => { bar.style.height = '2px'; });
}
window.yapper.onMeter(levels => {
  if (!document.getElementById('bar').classList.contains('listening')) return;
  bars.forEach((bar, index) => { bar.style.height = (2 + 10 * levels[index]) + 'px'; });
  clearTimeout(decay);
  decay = setTimeout(quiet, 220);
});

function render(status) {
  const state = status.ready ? status.state : (status.state === 'error' ? 'error' : 'loading');
  const bar = document.getElementById('bar');
  document.body.classList.toggle('side', status.dock === 'left' || status.dock === 'right');
  bar.className = `bar ${state}`;
  if (state !== 'listening') quiet();
  bar.setAttribute('aria-label', labels[state] || labels.idle);
}

window.yapper.onStatus(render);
window.yapper.snapshot().then(render);
