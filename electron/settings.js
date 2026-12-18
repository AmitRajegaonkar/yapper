const mic = document.getElementById('microphone');
const hotkey = document.getElementById('hotkey');
const cleanup = document.getElementById('cleanup');
const tone = document.getElementById('tone');
const computeDevice = document.getElementById('compute-device');
const speechModel = document.getElementById('speech-model');
const chooseModel = document.getElementById('choose-model');
const modelPath = document.getElementById('model-path');
const language = document.getElementById('language');
const previewInput = document.getElementById('preview-input');
const previewButton = document.getElementById('preview-button');
const previewOutput = document.getElementById('preview-output');
const postroll = document.getElementById('postroll');
const vocabulary = document.getElementById('vocabulary');
const corrections = document.getElementById('corrections');
let current = {};
let micSignature = '';
let vocabularySignature = '';
let correctionsSignature = '';
let previousEngineState = null;
let engineStateTimer;

function render(data) {
  current = data;
  language.value = data.language || 'english';
  language.disabled = !['idle', 'done', 'copied', 'error'].includes(data.state);
  const badge = document.getElementById('status');
  badge.textContent = data.ready ? 'Ready' : data.state === 'error' ? 'Error' : 'Starting';
  badge.classList.toggle('error', data.state === 'error');
  if (previousEngineState !== null && previousEngineState !== data.state) {
    badge.classList.add('changing');
    clearTimeout(engineStateTimer);
    engineStateTimer = setTimeout(() => badge.classList.remove('changing'), 220);
  }
  previousEngineState = data.state;
  document.getElementById('device').textContent = data.device ? `Inference: ${data.device}` : '';
  document.getElementById('last-timing').textContent = data.timing
    ? `Last dictation: ${data.timing.after_release_s}s processing after release (${data.timing.audio_s}s audio${data.timing.asr_s == null ? '' : `, ${data.timing.asr_s}s speech model, ${data.timing.cleanup_s}s cleanup`}).`
    : 'Dictate a sentence to see its timing here.';
  document.getElementById('model').textContent = `${data.model || 'Moonshine'} · runs on your computer`;
  const error = document.getElementById('error');
  speechModel.value = data.model || 'moonshine';
  chooseModel.hidden = !speechModel.value.startsWith('local-');
  chooseModel.disabled = !['idle', 'done', 'copied', 'error'].includes(data.state);
  speechModel.disabled = chooseModel.disabled;
  modelPath.textContent = data.modelPath ? `Selected: ${data.modelPath}` : 'Built-in model';
  error.textContent = data.error || '';
  error.style.display = data.error ? 'block' : 'none';
  cleanup.checked = !!data.cleanup;
  document.getElementById('cleanup-status').textContent = !data.cleanup ? 'Off' :
    data.cleanupError ? `Unavailable: ${data.cleanupError}` :
    data.cleanupStatus === true ? 'Model ready' : 'Loading model…';
  tone.value = data.tone || 'auto';
  computeDevice.value = data.deviceSetting === 'cpu' ? 'cpu' : 'gpu';
  computeDevice.disabled = !['idle', 'done', 'copied', 'error'].includes(data.state);
  previewOutput.textContent = data.previewState === 'running' ? 'Running Spokenly Cleanup 1 locally…' :
    data.previewState === 'error' ? `Preview failed: ${data.previewError}` :
    data.previewState === 'done' ? data.preview : 'Choose a tone and preview the result.';
  previewButton.disabled = data.previewState === 'running';
  hotkey.value = data.hotkey || 'ctrl_l';
  postroll.value = String(data.postroll ?? 0.4);
  const nextVocabulary = JSON.stringify(data.vocabulary || []);
  if (nextVocabulary !== vocabularySignature) {
    vocabularySignature = nextVocabulary;
    vocabulary.value = (data.vocabulary || []).join('\n');
  }
  const nextCorrections = JSON.stringify(data.corrections || {});
  if (nextCorrections !== correctionsSignature) {
    correctionsSignature = nextCorrections;
    corrections.value = Object.entries(data.corrections || {}).map(([key, value]) => `${key} = ${value}`).join('\n');
  }
  if (!Array.isArray(data.devices)) return;
  const selected = JSON.stringify(data.selected);
  const nextMicSignature = JSON.stringify([data.devices, selected]);
  if (nextMicSignature === micSignature) return;
  micSignature = nextMicSignature;
  mic.replaceChildren();
  const choices = [{ value: 'null', label: 'System default' }, ...data.devices.map(d => ({
    value: JSON.stringify({ name: d.name, hostapi: d.hostapi }), label: d.label || d.name,
  }))];
  for (const choice of choices) {
    const option = document.createElement('option');
    option.value = choice.value;
    option.textContent = choice.label;
    option.selected = choice.value === selected;
    mic.append(option);
  }
}

mic.addEventListener('change', () => window.yapper.command({ command: 'microphone', device: JSON.parse(mic.value) }));
hotkey.addEventListener('change', () => window.yapper.command({ command: 'hotkey', key: hotkey.value }));
postroll.addEventListener('change', () => window.yapper.command({ command: 'postroll', seconds: Number(postroll.value) }));
cleanup.addEventListener('change', () => window.yapper.command({ command: 'cleanup', enabled: cleanup.checked }));
tone.addEventListener('change', () => window.yapper.command({ command: 'tone', tone: tone.value }));
computeDevice.addEventListener('change', () => window.yapper.command({ command: 'device', mode: computeDevice.value }));
language.addEventListener('change', () => window.yapper.command({ command: 'language', language: language.value }));
async function selectLocalModel(model) {
  const path = await window.yapper.chooseModel(model);
  if (path) window.yapper.command({ command: 'model', model, path });
  else speechModel.value = current.model || 'moonshine';
}
speechModel.addEventListener('change', () => {
  if (speechModel.value.startsWith('local-')) selectLocalModel(speechModel.value);
  else window.yapper.command({ command: 'model', model: speechModel.value });
});
chooseModel.addEventListener('click', () => selectLocalModel(speechModel.value));
previewButton.addEventListener('click', () => {
  window.yapper.command({ command: 'cleanup_preview', text: previewInput.value, tone: tone.value });
});
document.getElementById('save-vocabulary').addEventListener('click', () => {
  const terms = vocabulary.value.split(/\r?\n/).map(term => term.trim()).filter(Boolean);
  window.yapper.command({ command: 'vocabulary', terms });
});
document.getElementById('save-corrections').addEventListener('click', () => {
  const rules = {};
  for (const line of corrections.value.split(/\r?\n/)) {
    if (!line.trim()) continue;
    const separator = line.indexOf('=');
    if (separator < 1 || !line.slice(separator + 1).trim()) {
      const error = document.getElementById('error');
      error.textContent = `Invalid dictionary line: ${line}`;
      error.style.display = 'block';
      return;
    }
    rules[line.slice(0, separator).trim()] = line.slice(separator + 1).trim();
  }
  window.yapper.command({ command: 'corrections', rules });
});
window.yapper.onStatus(render);
window.yapper.snapshot().then(render);
