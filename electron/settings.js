const mic = document.getElementById('microphone');
const shortcutsDialog = document.getElementById('shortcuts-dialog');
const cleanup = document.getElementById('cleanup');
const tone = document.getElementById('tone');
const structure = document.getElementById('cleanup-structure');
const computeDevice = document.getElementById('compute-device');
const cleanupDevice = document.getElementById('cleanup-device');
const speechModel = document.getElementById('speech-model');
const chooseModel = document.getElementById('choose-model');
const modelPath = document.getElementById('model-path');
const language = document.getElementById('language');
const postroll = document.getElementById('postroll');
const vocabulary = document.getElementById('vocabulary');
const corrections = document.getElementById('corrections');
let current = {};
let micSignature = '';
let vocabularySignature = '';
let correctionsSignature = '';
let previousEngineState = null;
let engineStateTimer;
let developerSignature = '';

function saveDeveloper(workspace = current.developerWorkspace || null) {
  try {
    const terms = JSON.parse(document.getElementById('developer-terms').value);
    document.getElementById('developer-error').textContent = '';
    window.yapper.command({command:'developer', enabled:document.getElementById('developer-mode').checked, workspace, terms});
  } catch (error) {
    document.getElementById('developer-error').textContent = error.message;
  }
}

function renderDownload(data) {
  const download = data.download;
  const card = document.getElementById('download-progress');
  const startup = document.getElementById('startup-progress');
  card.hidden = !download;
  startup.hidden = !!download || data.ready || data.state === 'error';
  startup.textContent = data.benchmarkProgress || 'Preparing your speech engine…';
  if (!download) return;
  const mb = bytes => `${(bytes / 1000000).toFixed(1)} MB`;
  const percent = download.total > 0 ? Math.min(100, download.received / download.total * 100) : null;
  const failed = download.state === 'failed';
  document.getElementById('download-name').textContent = `${failed ? 'Download failed' : 'Downloading'} · ${download.name}`;
  document.getElementById('download-percent').textContent = percent === null ? '' : `${Math.floor(percent)}%`;
  const bar = document.getElementById('download-bar');
  if (percent === null) bar.removeAttribute('value');
  else bar.value = percent;
  document.getElementById('download-size').textContent = `${mb(download.received)} / ${download.total ? mb(download.total) : 'Calculating size…'}`;
  const remaining = download.total && download.speed > 0 ? Math.ceil(Math.max(0, download.total - download.received) / download.speed) : null;
  const eta = remaining === null ? '' : remaining >= 60 ? ` · ${Math.floor(remaining / 60)}m ${remaining % 60}s left` : ` · ${remaining}s left`;
  document.getElementById('download-speed').textContent = failed ? 'Check your connection and retry.' : download.speed > 0 ? `${mb(download.speed)}/s${eta}` : 'Connecting…';
}

function render(data) {
  current = data;
  const localApi = data.localApi || {};
  document.getElementById('local-api').checked = !!localApi.enabled;
  document.getElementById('local-api-details').hidden = !localApi.enabled;
  document.getElementById('local-api-url').value = localApi.url || '';
  document.getElementById('local-api-key').value = localApi.token || '';
  document.getElementById('local-api-status').textContent = localApi.error || (localApi.running ? 'Listening on this PC' : 'Off');
  document.getElementById('voice-send').checked = !!data.voiceSend;
  if (data.developerTerms) {
    const signature = JSON.stringify(data.developerTerms);
    if (signature !== developerSignature) {
      developerSignature = signature;
      document.getElementById('developer-terms').value = JSON.stringify(data.developerTerms, null, 2);
    }
    document.getElementById('developer-mode').checked = !!data.developerMode;
    document.getElementById('developer-workspace').textContent = data.developerWorkspace || 'No folder selected';
  }
  renderDownload(data);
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
  document.getElementById('device').textContent = data.benchmarkProgress || (data.device ? `Inference: ${data.device}` : '');
  document.getElementById('last-timing').textContent = data.timing
    ? `Last dictation: ${data.timing.after_release_s}s processing after release (${data.timing.audio_s}s audio${data.timing.asr_s == null ? '' : `, ${data.timing.asr_s}s speech model, ${data.timing.cleanup_s}s cleanup`}).`
    : 'Dictate a sentence to see its timing here.';
  document.getElementById('model').textContent = `${data.model === 'cohere-nano' ? 'Cohere Transcribe Nano' : data.model || 'Cohere Transcribe Nano'} · runs on your computer`;
  const error = document.getElementById('error');
  speechModel.value = data.model || 'cohere-nano';
  chooseModel.hidden = !speechModel.value.startsWith('local-');
  chooseModel.disabled = !['idle', 'done', 'copied', 'error'].includes(data.state);
  speechModel.disabled = chooseModel.disabled;
  modelPath.textContent = data.modelPath ? `Selected: ${data.modelPath}` : 'Built-in model';
  error.textContent = data.error || '';
  error.style.display = data.error ? 'block' : 'none';
  cleanup.checked = !!data.cleanup;
  document.getElementById('cleanup-status').textContent = !data.cleanup ? 'Off' :
    data.cleanupError ? `Unavailable: ${data.cleanupError}` :
    data.cleanupStatus === true ? `Model ready · ${data.cleanupBackend || 'Local'}` : 'Loading model…';
  cleanupDevice.value = data.cleanupDevice || 'cpu';
  cleanupDevice.disabled = !['idle', 'done', 'copied', 'error'].includes(data.state);
  const available = data.language !== 'hinglish' && data.cleanupAvailable !== false;
  document.getElementById('english-cleanup').hidden = !available;
  document.getElementById('english-writing').hidden = !available;
  document.getElementById('hinglish-cleanup-note').hidden = available;
  tone.value = data.tone || 'semi-formal';
  structure.value = data.structure || 'lists';
  computeDevice.value = data.deviceSetting === 'cpu' ? 'cpu' : 'gpu';
  computeDevice.disabled = !['idle', 'done', 'copied', 'error'].includes(data.state);
  renderShortcuts(data);
  postroll.value = String(data.postroll ?? 0.4);
  const nextVocabulary = JSON.stringify([data.vocabulary || [], data.spelling || {}]);
  if (nextVocabulary !== vocabularySignature) {
    vocabularySignature = nextVocabulary;
    vocabulary.value = (data.vocabulary || []).join('\n');
    renderWords(data.vocabulary || []);
  }
  const nextCorrections = JSON.stringify(data.corrections || {});
  if (nextCorrections !== correctionsSignature) {
    correctionsSignature = nextCorrections;
    corrections.value = Object.entries(data.corrections || {}).map(([key, value]) => `${key} = ${value}`).join('\n');
    renderSnippets(data.corrections || {});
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
const shortcutGroups = {hold:['Push to talk','Hold to record, release to insert.'],toggle:['Hands-free mode','Double-tap Left Ctrl to start and stop, or use your assigned shortcut.'],enter:['Press Enter','Send Enter in the focused application.']};
const shortcutLabels = {ctrl_l:'Left Ctrl',ctrl_r:'Right Ctrl',alt_l:'Left Alt',alt_r:'Right Alt',shift_l:'Left Shift',shift_r:'Right Shift',cmd:'Left Win',cmd_r:'Right Win',mouse_middle:'Middle Click',mouse_x1:'Mouse Back',mouse_x2:'Mouse Forward',space:'Space',scroll_lock:'Scroll Lock'};
const defaults = () => ({hold:['ctrl_l'],toggle:['double_ctrl_l'],enter:[]});
const capturePanel = document.getElementById('shortcut-capture');
const captureTarget = document.getElementById('capture-target');
const captureSave = document.getElementById('capture-save');
const shortcutError = document.getElementById('shortcut-error');
let editingBinding = null, capturedBinding = '', pressedCapture = new Set(), chordCapture = new Set();
let pendingBindings = null;
let shortcutSignature = '';
function currentBindings() {
  return current.shortcuts || {hold:[current.hotkey || 'ctrl_l'],toggle:current.handsfreeHotkey && current.handsfreeHotkey !== 'none' ? [current.handsfreeHotkey] : [],enter:[]};
}
function shortcutLabel(spec) {
  if (spec === 'double_ctrl_l') return 'Double tap Left Ctrl';
  return spec.split('+').map(key => shortcutLabels[key] || key.toUpperCase()).join(' + ');
}
function renderShortcuts(data) {
  const bindings = currentBindings();
  if (pendingBindings && JSON.stringify(bindings) === JSON.stringify(pendingBindings)) {
    pendingBindings = null;
    endCapture();
    return;
  }
  if (pendingBindings && data.error) {
    pendingBindings = null;
    captureSave.disabled = false;
  }
  document.getElementById('shortcut-summary').textContent = Object.values(bindings).flat().length + ' assigned shortcuts';
  shortcutError.textContent = shortcutsDialog.open ? data.error || '' : '';
  if (editingBinding && data.shortcutCapture && !capturedBinding && !pressedCapture.size) {
    captureTarget.textContent = 'Press keys or click a mouse button';
    captureTarget.focus({preventScroll:true});
  }
  if (editingBinding && !pendingBindings) captureSave.disabled = !capturedBinding || !data.shortcutCapture;
  const busy = !data.ready || ['listening','processing'].includes(data.state);
  document.getElementById('shortcut-reset').disabled = busy || !!editingBinding;
  const signature = JSON.stringify([bindings,busy,!!editingBinding]);
  if (signature === shortcutSignature) return;
  shortcutSignature = signature;
  const container = document.getElementById('shortcut-groups'); container.replaceChildren();
  for (const [group,[title,description]] of Object.entries(shortcutGroups)) {
    const section = document.createElement('section'); section.className = 'shortcut-row';
    const intro = document.createElement('div'); const heading = document.createElement('h3'); heading.textContent = title;
    const copy = document.createElement('p'); copy.textContent = description; intro.append(heading,copy);
    const list = document.createElement('div'); list.className = 'shortcut-bindings';
    bindings[group].forEach((spec,index) => {
      const row = document.createElement('div'); row.className = 'shortcut-binding';
      const edit = document.createElement('button'); edit.className = 'shortcut-edit'; edit.disabled = busy || !!editingBinding;
      edit.setAttribute('aria-label',`Edit ${title}: ${shortcutLabel(spec)}`);
      const label = document.createElement('span'); label.className = 'shortcut-key-label'; label.textContent = shortcutLabel(spec) || 'Unassigned';
      const pencil = document.createElement('span'); pencil.className = 'shortcut-pencil'; pencil.textContent = '✎'; pencil.setAttribute('aria-hidden','true'); edit.append(label,pencil);
      edit.onclick = () => beginCapture(group,index);
      const remove = document.createElement('button'); remove.textContent = '×'; remove.setAttribute('aria-label',`Remove ${shortcutLabel(spec)}`); remove.disabled = busy || !!editingBinding;
      remove.onclick = () => { const next = structuredClone(currentBindings()); next[group].splice(index,1); window.yapper.command({command:'shortcuts',bindings:next}); };
      row.append(edit,remove); list.append(row);
    });
    const add = document.createElement('button'); add.textContent = '+ Add shortcut'; add.disabled = busy || !!editingBinding || bindings[group].length >= 12; add.onclick = () => beginCapture(group,-1); list.append(add);
    section.append(intro,list); container.append(section);
  }
}
function beginCapture(group,index) {
  editingBinding = {group,index}; capturedBinding = ''; pressedCapture.clear(); chordCapture.clear();
  document.querySelector('[data-mouse-binding="mouse_middle"]').hidden = group === 'enter';
  capturePanel.hidden = false; captureTarget.textContent = 'Preparing shortcut recorder…'; captureSave.disabled = true;
  document.getElementById('capture-title').textContent = `Record ${shortcutGroups[group][0]} shortcut`;
  window.yapper.command({command:'shortcut_capture',active:true});
  renderShortcuts(current); capturePanel.scrollIntoView({block:'nearest'}); captureTarget.focus({preventScroll:true});
}
function endCapture() {
  if (!editingBinding) return;
  editingBinding = null; pendingBindings = null; pressedCapture.clear(); chordCapture.clear(); capturePanel.hidden = true;
  window.yapper.command({command:'shortcut_capture',active:false}); renderShortcuts(current);
}
const codeNames = {ControlLeft:'ctrl_l',ControlRight:'ctrl_r',AltLeft:'alt_l',AltRight:'alt_r',ShiftLeft:'shift_l',ShiftRight:'shift_r',MetaLeft:'cmd',MetaRight:'cmd_r',Space:'space',Tab:'tab',ScrollLock:'scroll_lock',Pause:'pause',PageUp:'page_up',PageDown:'page_down',ArrowUp:'up',ArrowDown:'down',ArrowLeft:'left',ArrowRight:'right',Insert:'insert',Delete:'delete',Home:'home',End:'end'};
function capturedKey(code) {
  if (codeNames[code]) return codeNames[code];
  if (/^Key[A-Z]$/.test(code)) return code.slice(3).toLowerCase();
  if (/^Digit[0-9]$/.test(code)) return code.slice(5);
  if (/^F(?:[1-9]|1[0-9]|2[0-4])$/.test(code)) return code.toLowerCase();
  return '';
}
function setCaptured(spec) {
  if (editingBinding?.group === 'enter' && spec === 'mouse_middle') {
    shortcutError.textContent = 'Middle Click is reserved for its normal action. Choose another shortcut.';
    return;
  }
  capturedBinding = spec; captureTarget.textContent = shortcutLabel(spec); captureSave.disabled = !spec || !current.shortcutCapture || !!pendingBindings;
}
shortcutsDialog.addEventListener('keydown', event => {
  if (!editingBinding || event.target !== captureTarget) return;
  event.preventDefault(); event.stopPropagation();
  if (event.code === 'Escape') { endCapture(); return; }
  if (!current.shortcutCapture || event.repeat) return;
  const key = capturedKey(event.code);
  if (!key) { shortcutError.textContent = 'Choose a supported key or mouse button.'; return; }
  if (!pressedCapture.size) { chordCapture.clear(); captureSave.disabled = true; }
  pressedCapture.add(key); chordCapture.add(key);
  captureTarget.textContent = shortcutLabel([...chordCapture].join('+'));
});
shortcutsDialog.addEventListener('keyup', event => {
  if (!editingBinding || event.target !== captureTarget) return;
  event.preventDefault(); pressedCapture.delete(capturedKey(event.code));
  if (!pressedCapture.size && chordCapture.size) {
    const spec = [...chordCapture].join('+');
    setCaptured(editingBinding.group === 'toggle' && spec === 'ctrl_l' ? 'double_ctrl_l' : spec);
  }
});
captureTarget.addEventListener('pointerdown', event => {
  const mouseKey = {1:'mouse_middle',3:'mouse_x1',4:'mouse_x2'}[event.button];
  if (editingBinding && current.shortcutCapture && mouseKey) { event.preventDefault(); setCaptured(mouseKey); }
});
captureTarget.addEventListener('auxclick', event => event.preventDefault());
document.querySelectorAll('[data-mouse-binding]').forEach(button => button.onclick = () => {
  if (editingBinding) setCaptured(button.dataset.mouseBinding);
});
captureSave.onclick = () => {
  if (!editingBinding || !capturedBinding || !current.shortcutCapture || pendingBindings) return;
  const next = structuredClone(currentBindings()), {group,index} = editingBinding;
  const identity = spec => spec.split('+').sort().join('+');
  if (capturedBinding.split('+').length > 4 || (group !== 'hold' && capturedBinding.split('+').every(k => /^(ctrl|alt|shift|cmd)/.test(k)))) { shortcutError.textContent = 'Use up to four keys. For hands-free mode, select Left Ctrl or a shortcut containing a non-modifier key.'; return; }
  if (index >= 0) next[group].splice(index,1);
  if (Object.values(next).flat().some(spec => identity(spec) === identity(capturedBinding))) { shortcutError.textContent = 'This shortcut is already assigned.'; return; }
  next[group].splice(index < 0 ? next[group].length : index,0,capturedBinding);
  pendingBindings = next;
  captureSave.disabled = true;
  window.yapper.command({command:'shortcuts',bindings:next});
};
document.getElementById('capture-cancel').onclick = endCapture;
document.getElementById('open-shortcuts').onclick = () => shortcutsDialog.showModal();
document.getElementById('shortcut-close').onclick = document.getElementById('shortcut-done').onclick = () => shortcutsDialog.close();
document.getElementById('shortcut-reset').onclick = () => window.yapper.command({command:'shortcuts',bindings:defaults()});
shortcutsDialog.addEventListener('close', endCapture);
window.addEventListener('blur', endCapture);

postroll.addEventListener('change', () => window.yapper.command({ command: 'postroll', seconds: Number(postroll.value) }));
cleanup.addEventListener('change', () => window.yapper.command({ command: 'cleanup', enabled: cleanup.checked }));
for (const control of [tone, structure]) {
  control.addEventListener('change', () => window.yapper.command({command:'tone', tone:tone.value, structure:structure.value, context:'general'}));
}
computeDevice.addEventListener('change', () => window.yapper.command({ command: 'device', mode: computeDevice.value }));
cleanupDevice.addEventListener('change', () => window.yapper.command({ command: 'cleanup_device', mode: cleanupDevice.value }));
language.addEventListener('change', () => window.yapper.command({ command: 'language', language: language.value }));
async function selectLocalModel(model) {
  const path = await window.yapper.chooseModel(model);
  if (path) window.yapper.command({ command: 'model', model, path });
  else speechModel.value = current.model || 'cohere-nano';
}
speechModel.addEventListener('change', () => {
  if (speechModel.value.startsWith('local-')) selectLocalModel(speechModel.value);
  else window.yapper.command({ command: 'model', model: speechModel.value });
});
chooseModel.addEventListener('click', () => selectLocalModel(speechModel.value));
document.getElementById('voice-send').onchange = event => window.yapper.command({command:'voice_send', enabled:event.target.checked});
document.getElementById('local-api').onchange = event => window.yapper.command({command:'local_api', enabled:event.target.checked});
document.getElementById('developer-mode').onchange = () => saveDeveloper();
document.getElementById('choose-workspace').onclick = async () => {
  const folder = await window.yapper.chooseWorkspace();
  if (folder) saveDeveloper(folder);
};
document.getElementById('clear-workspace').onclick = () => saveDeveloper(null);
document.getElementById('save-developer-terms').onclick = () => saveDeveloper();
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

const snippetDialog = document.getElementById('snippet-dialog');
const wordDialog = document.getElementById('word-dialog');
const wordInput = document.getElementById('word-input');
const wordCorrection = document.getElementById('word-correction');
const misspelling = document.getElementById('word-misspelling');
let editingWord = null;
function renderWords(words) {
  const list = document.getElementById('word-list'); list.replaceChildren();
  const query = document.getElementById('word-search').value.trim().toLowerCase();
  const order = document.getElementById('word-sort').value;
  const entries = [...words.map(word => ({word, from:null})), ...Object.entries(current.spelling || {}).map(([from,word]) => ({word,from}))].filter(item => `${item.from || ''} ${item.word}`.toLowerCase().includes(query));
  if (order !== 'recent') entries.sort((a,b) => (order === 'asc' ? 1 : -1) * a.word.localeCompare(b.word));
  document.getElementById('word-total').textContent = `${entries.length} entries`;
  const empty = document.getElementById('word-empty'); empty.hidden = entries.length > 0;
  empty.textContent = query ? 'No matching words.' : 'No words yet. Add a name or technical term.';
  for (const {word, from} of entries) {
    const row = document.createElement('article');
    const label = document.createElement('span'); label.textContent = from ? `${from} → ${word}` : word;
    const actions = document.createElement('div'); actions.className = 'actions';
    const edit = document.createElement('button'); edit.textContent = 'Edit'; edit.onclick = () => openWord({word,from});
    const remove = document.createElement('button'); remove.textContent = 'Delete';
    remove.onclick = () => {
      if (from) { const rules = {...current.spelling}; delete rules[from]; window.yapper.command({command:'spelling', rules}); }
      else window.yapper.command({command:'vocabulary', terms:(current.vocabulary || []).filter(item => item !== word)});
    };
    actions.append(edit,remove); row.append(label, actions); list.append(row);
  }
}
function updateWordFields() {
  document.getElementById('word-misspelling-field').hidden = !wordCorrection.checked;
  misspelling.required = wordCorrection.checked;
  document.getElementById('word-label').textContent = wordCorrection.checked ? 'Correct spelling' : 'Word or phrase';
}
function openWord(entry = null) {
  editingWord = entry;
  wordInput.value = entry?.word || ''; misspelling.value = entry?.from || '';
  wordCorrection.checked = !!entry?.from; wordCorrection.disabled = !!entry;
  document.getElementById('word-title').textContent = entry ? 'Edit vocabulary' : 'Add to vocabulary';
  document.getElementById('word-save').textContent = entry ? 'Save changes' : 'Add word';
  document.getElementById('word-error').textContent = ''; updateWordFields(); wordDialog.showModal();
}
wordCorrection.onchange = updateWordFields;
document.getElementById('add-word').onclick = () => openWord();
document.getElementById('guide-add-word').onclick = () => openWord();
document.getElementById('word-search').oninput = () => renderWords(current.vocabulary || []);
document.getElementById('word-sort').onchange = () => renderWords(current.vocabulary || []);
document.getElementById('refresh-words').onclick = () => window.yapper.snapshot().then(render);
const dictionaryGuide = document.getElementById('dictionary-guide');
dictionaryGuide.hidden = localStorage.getItem('dictionary-guide-dismissed') === 'true';
document.getElementById('dismiss-dictionary-guide').onclick = () => { dictionaryGuide.hidden = true; localStorage.setItem('dictionary-guide-dismissed','true'); };
document.getElementById('word-cancel').onclick = () => wordDialog.close();
document.getElementById('word-form').onsubmit = event => {
  event.preventDefault();
  const word = wordInput.value.trim();
  const words = (current.vocabulary || []).filter(item => item !== editingWord?.word);
  if (!word) return;
  if (wordCorrection.checked) {
    const from = misspelling.value.trim().toLowerCase();
    const rules = Object.assign(Object.create(null), current.spelling || {});
    if (editingWord?.from) delete rules[editingWord.from];
    if (!from || Object.hasOwn(rules,from) || Object.keys(rules).length >= 100) { document.getElementById('word-error').textContent = 'Use a unique misspelling. Up to 100 corrections are supported.'; return; }
    rules[from] = word;
    window.yapper.command({command:'spelling', rules}); wordDialog.close(); return;
  }
  if (words.length >= 20 || words.some(item => item.toLowerCase() === word.toLowerCase())) {
    document.getElementById('word-error').textContent = 'Use a new word; the vocabulary can contain up to 20 terms.'; return;
  }
  window.yapper.command({command:'vocabulary', terms:[...words,word]}); wordDialog.close();
};
const wordFile = document.getElementById('word-file');
document.getElementById('import-words').onclick = () => wordFile.click();
const exportWords = document.createElement('button');
exportWords.textContent = 'Export';
exportWords.onclick = async () => {
  try {
    if (await window.yapper.library('export-dictionary')) document.getElementById('word-import-status').textContent = 'Dictionary exported.';
  } catch (error) { document.getElementById('word-import-status').textContent = error.message; }
};
document.getElementById('import-words').after(exportWords);
wordFile.onchange = async () => {
  const file = wordFile.files[0]; if (!file) return;
  const status = document.getElementById('word-import-status');
  try {
    if (file.size > 100000) throw Error('File is too large.');
    const text = await file.text();
    const parsed = file.name.toLowerCase().endsWith('.json') ? JSON.parse(text) : text.split(/\r?\n/).filter(line => line.trim());
    const imported = Array.isArray(parsed) ? parsed : parsed?.vocabulary;
    if (!Array.isArray(imported) || imported.some(term => typeof term !== 'string' || !term.trim() || term.trim().length > 60)) throw Error('Use a JSON array of words or a text file with one word or phrase per line (up to 60 characters).');
    const words = [...(current.vocabulary || [])];
    for (const term of imported) if (!words.some(word => word.toLowerCase() === term.trim().toLowerCase())) words.push(term.trim());
    if (words.length > 20) throw Error('Import exceeds the 20 recognition term limit.');
    const rules = Object.assign(Object.create(null), current.spelling || {});
    if (!Array.isArray(parsed)) {
      if (!parsed.spelling || typeof parsed.spelling !== 'object' || Array.isArray(parsed.spelling)) throw Error('Invalid dictionary backup.');
      for (const [from,to] of Object.entries(parsed.spelling)) {
        const key = from.trim().toLowerCase();
        if (!key || key.length > 60 || typeof to !== 'string' || !to.trim() || to.trim().length > 60) throw Error('Invalid spelling correction.');
        if (!Object.hasOwn(rules,key)) rules[key]=to.trim();
      }
      if (Object.keys(rules).length > 100) throw Error('Import exceeds the 100 correction limit.');
      window.yapper.command({command:'spelling', rules});
    }
    window.yapper.command({command:'vocabulary', terms:words}); status.textContent = 'Dictionary import submitted. Existing terms were kept.';
  } catch (error) { status.textContent = error.message; }
  finally { wordFile.value = ''; }
};
const snippetPhrase = document.getElementById('snippet-phrase');
const snippetText = document.getElementById('snippet-text');
let editingSnippet = null;
function renderSnippets(rules) {
  const list = document.getElementById('snippet-list');
  list.replaceChildren();
  const query = document.getElementById('snippet-search').value.trim().toLowerCase();
  const order = document.getElementById('snippet-sort').value;
  const entries = Object.entries(rules).filter(([phrase, text]) => `${phrase} ${text}`.toLowerCase().includes(query));
  if (order !== 'recent') entries.sort(([a], [b]) => order === 'asc' ? a.localeCompare(b) : b.localeCompare(a));
  const empty = document.getElementById('snippet-empty');
  empty.hidden = entries.length > 0;
  empty.textContent = query ? 'No snippets match your search.' : 'No snippets yet. Add a phrase and its replacement.';
  document.getElementById('snippet-total').textContent = `${entries.length} snippets`;
  for (const [phrase, text] of entries) {
    const row = document.createElement('article');
    const key = document.createElement('strong'); key.textContent = phrase;
    const value = document.createElement('p'); value.textContent = text;
    const actions = document.createElement('div'); actions.className = 'actions';
    const edit = document.createElement('button'); edit.textContent = 'Edit';
    edit.onclick = () => openSnippet(phrase, text);
    const remove = document.createElement('button'); remove.textContent = 'Delete';
    remove.onclick = () => {
      if (!confirm(`Delete the snippet “${phrase}”?`)) return;
      const next = {...current.corrections}; delete next[phrase];
      window.yapper.command({command:'corrections', rules:next});
    };
    actions.append(edit, remove); row.append(key, value, actions); list.append(row);
  }
}
function openSnippet(phrase = '', text = '') {
  editingSnippet = phrase || null;
  document.getElementById('snippet-title').textContent = phrase ? 'Edit snippet' : 'Add snippet';
  snippetPhrase.value = phrase; snippetText.value = text;
  document.getElementById('snippet-save').textContent = phrase ? 'Save changes' : 'Add snippet';
  updateSnippetCount();
  document.getElementById('snippet-error').textContent = '';
  snippetDialog.showModal(); snippetPhrase.focus();
}
document.getElementById('add-snippet').onclick = () => openSnippet();
document.getElementById('guide-add-snippet').onclick = () => openSnippet();
document.getElementById('snippet-search').oninput = () => renderSnippets(current.corrections || {});
document.getElementById('snippet-sort').onchange = () => renderSnippets(current.corrections || {});
document.getElementById('refresh-snippets').onclick = async () => {
  try { render(await window.yapper.snapshot()); }
  catch { document.getElementById('snippet-import-status').textContent = 'Could not refresh snippets.'; }
};
const snippetGuide = document.getElementById('snippet-guide');
snippetGuide.hidden = localStorage.getItem('snippet-guide-dismissed') === 'true';
document.getElementById('dismiss-snippet-guide').onclick = () => {
  snippetGuide.hidden = true;
  localStorage.setItem('snippet-guide-dismissed', 'true');
};
function updateSnippetCount() {
  document.getElementById('snippet-count').textContent = `${snippetText.value.length} / 4000`;
}
snippetText.addEventListener('input', updateSnippetCount);
document.querySelectorAll('[data-format]').forEach(button => button.onclick = () => {
  const start = snippetText.selectionStart, end = snippetText.selectionEnd;
  const selected = snippetText.value.slice(start, end);
  const format = button.dataset.format;
  let replacement;
  if (format === 'bold') replacement = `**${selected || 'text'}**`;
  else if (format === 'italic') replacement = `*${selected || 'text'}*`;
  else if (format === 'link') replacement = `[${selected || 'link'}](https://example.com)`;
  else replacement = (selected || 'Item').split('\n').map((line, i) => `${format === 'number' ? `${i + 1}.` : '-'} ${line}`).join('\n');
  if (snippetText.value.length - (end - start) + replacement.length > 4000) return;
  snippetText.setRangeText(replacement, start, end, 'select');
  snippetText.focus(); updateSnippetCount();
});
const snippetFile = document.getElementById('snippet-file');
document.getElementById('import-snippets').onclick = () => {
  document.getElementById('snippet-import-status').textContent = 'Import a JSON object mapping spoken phrases to replacement text.';
  snippetFile.click();
};
snippetFile.onchange = async () => {
  const file = snippetFile.files[0];
  if (!file) return;
  const status = document.getElementById('snippet-import-status');
  try {
    if (file.size > 3000000) throw Error('The import file is too large.');
    const imported = JSON.parse(await file.text());
    if (!imported || typeof imported !== 'object' || Array.isArray(imported)) throw Error('Use a JSON object of phrase and text pairs.');
    const rules = Object.assign(Object.create(null), current.corrections || {});
    let added = 0;
    for (const [rawPhrase, rawText] of Object.entries(imported)) {
      const phrase = rawPhrase.trim().toLowerCase();
      if (!phrase || phrase.length > 80 || typeof rawText !== 'string' || !rawText.trim() || rawText.trim().length > 4000) throw Error('Every phrase must have 1–80 characters and replacement text of 1–4000 characters.');
      if (!Object.hasOwn(rules, phrase)) { rules[phrase] = rawText.trim(); added++; }
    }
    if (Object.keys(rules).length > 100) throw Error('Import would exceed the 100 snippet limit.');
    if (added) window.yapper.command({command:'corrections', rules});
    status.textContent = added ? `Import submitted for ${added} new snippets. Existing phrases were kept.` : 'No new phrases to import.';
  } catch (error) { status.textContent = error.message; }
  finally { snippetFile.value = ''; }
};
document.getElementById('snippet-cancel').onclick = () => snippetDialog.close();
document.getElementById('snippet-form').onsubmit = event => {
  event.preventDefault();
  const phrase = snippetPhrase.value.trim().toLowerCase(), text = snippetText.value.trim();
  const rules = {...current.corrections};
  if (!phrase || !text) return;
  if (phrase.length > 80 || text.length > 4000 || (phrase !== editingSnippet && Object.hasOwn(rules, phrase))) {
    document.getElementById('snippet-error').textContent = 'Use a unique phrase of up to 80 characters and text of up to 4,000 characters.';
    return;
  }
  if (editingSnippet) delete rules[editingSnippet];
  if (Object.keys(rules).length >= 100) { document.getElementById('snippet-error').textContent = 'You can save up to 100 snippets.'; return; }
  rules[phrase] = text;
  window.yapper.command({command:'corrections', rules});
  snippetDialog.close();
};
