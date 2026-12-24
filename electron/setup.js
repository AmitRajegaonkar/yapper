const $ = id => document.getElementById(id);
const steps = ['permission','mic-test','shortcut-test','shortcut-options','profile-step','language-step','preparation-step'];
const titles = ['Allow microphone access','Test your microphone','Test your shortcut','Set up shortcuts','Make Yapper yours','Choose your language','Preparing Yapper'];
const descriptions = [
  'Yapper needs your microphone to transcribe speech. Audio stays on your computer.',
  'Speak normally and check that the violet bars respond.',
  'Press the selected key to confirm that your keyboard sends it.',
  'Choose how you want to dictate and send messages.',
  'Tell us what to call you on this computer.',
  'English uses Cohere Transcribe Nano. Hinglish uses Whisper Tiny Hinglish V2 int8.',
  'We are downloading your models and benchmarking your computer. Yapper will open automatically when everything is ready.',
];
let step = 0, stream, audioContext, analyser, sample, meterTimer, selectedLanguage = 'english';
function show(index) {
  step = index;
  steps.forEach((id, i) => $(id).hidden = i !== index);
  $('title').textContent = titles[index];
  $('description').textContent = descriptions[index];
  $('progress').textContent = `Step ${index + 1} of ${steps.length}`;
  if (index === 3) $('setup-hold-label').textContent = $('shortcut').selectedOptions[0].textContent;
  $('back').hidden = index === 0 || index === 6;
  if (steps[index] === 'profile-step') $('setup-name').focus();
}
function stopMicrophone() {
  clearInterval(meterTimer);
  stream?.getTracks().forEach(track => track.stop());
  stream = null;
  audioContext?.close();
  audioContext = null;
}
async function startMicrophone(deviceId) {
  stopMicrophone();
  stream = await navigator.mediaDevices.getUserMedia({audio:deviceId ? {deviceId:{exact:deviceId}} : true});
  audioContext = new AudioContext();
  await audioContext.resume();
  analyser = audioContext.createAnalyser();
  analyser.fftSize = 512;
  audioContext.createMediaStreamSource(stream).connect(analyser);
  sample = new Uint8Array(analyser.fftSize);
  const bars = [...$('meter').children];
  meterTimer = setInterval(() => {
    analyser.getByteTimeDomainData(sample);
    const chunk = Math.floor(sample.length / bars.length);
    bars.forEach((bar, i) => {
      let total = 0;
      for (let j = i * chunk; j < (i + 1) * chunk; j++) total += (sample[j] - 128) ** 2;
      const volume = Math.sqrt(total / chunk) / 128;
      bar.style.height = `${12 + Math.min(48, volume * 360)}px`;
    });
  }, 80);
  const devices = (await navigator.mediaDevices.enumerateDevices()).filter(device => device.kind === 'audioinput');
  $('microphones').replaceChildren(...devices.map(device => {
    const option = document.createElement('option');
    option.value = device.deviceId;
    option.textContent = device.label || 'Microphone';
    option.selected = device.deviceId === stream.getAudioTracks()[0].getSettings().deviceId;
    return option;
  }));
}
$('allow').onclick = async () => {
  try { await startMicrophone(); show(1); }
  catch (error) { $('permission-error').textContent = `Microphone access failed: ${error.message}. Check Windows microphone privacy settings, then try again.`; }
};
$('microphones').onchange = async () => {
  try { await startMicrophone($('microphones').value); $('mic-error').textContent = ''; }
  catch (error) { $('mic-error').textContent = `Could not open that microphone: ${error.message}`; }
};
$('mic-next').onclick = () => { stopMicrophone(); show(2); };
$('back').onclick = () => {
  if (step === 1) stopMicrophone();
  if (step === 2) startMicrophone().catch(error => $('mic-error').textContent = error.message);
  show(step - 1);
};
const keyCodes = {ControlLeft:'ctrl_l',ControlRight:'ctrl_r',AltLeft:'alt_l',AltRight:'alt_r',F8:'f8',F9:'f9',Pause:'pause',ScrollLock:'scroll_lock'};
function setShortcut() { $('key-label').textContent = $('shortcut').selectedOptions[0].textContent; $('key-result').textContent = `Press ${$('key-label').textContent} to test it.`; $('key-next').disabled = true; }
$('shortcut').onchange = setShortcut;
document.addEventListener('keydown', event => {
  if (step !== 2) return;
  const detected = keyCodes[event.code];
  if (detected && !(event.ctrlKey && !detected.startsWith('ctrl')) &&
      !(event.altKey && !detected.startsWith('alt')) && !event.metaKey) {
    $('shortcut').value = detected;
    $('key-label').textContent = $('shortcut').selectedOptions[0].textContent;
    $('key-label').classList.add('active'); $('key-result').textContent = 'Shortcut detected'; $('key-next').disabled = false;
    event.preventDefault();
  }
});
document.addEventListener('keyup', () => $('key-label').classList.remove('active'));
$('key-next').onclick = $('skip-key').onclick = () => show(3);
$('shortcut-options-next').onclick = () => {
  const chosen = [$('shortcut').value, $('setup-toggle').value, $('setup-enter').value].filter(value => value !== 'none');
  if (new Set(chosen).size !== chosen.length) {
    $('setup-shortcut-error').textContent = 'Choose a different shortcut for each action.';
    return;
  }
  $('setup-shortcut-error').textContent = '';
  show(4);
};
$('profile-form').onsubmit = event => {
  event.preventDefault();
  const input = $('setup-name');
  input.value = input.value.trim();
  if (!input.reportValidity()) return;
  show(5);
};
document.querySelectorAll('[data-language]').forEach(button => button.onclick = () => {
  selectedLanguage = button.dataset.language;
  document.querySelectorAll('[data-language]').forEach(item => item.classList.toggle('selected', item === button));
});
$('finish').onclick = async () => {
  $('finish').disabled = true;
  $('finish').textContent = 'You’re all set';
  $('finish').classList.add('completing');
  try {
    const microphoneLabel = $('microphones').selectedOptions[0]?.textContent || '';
    stopMicrophone();
    show(6);
    await window.yapper.finishSetup({language:selectedLanguage, displayName:$('setup-name').value.trim(), hotkey:$('shortcut').value, microphoneLabel,
      shortcuts:{hold:[$('shortcut').value],toggle:$('setup-toggle').value === 'none' ? [] : [$('setup-toggle').value],enter:$('setup-enter').value === 'none' ? [] : [$('setup-enter').value]}});
  }
  catch (error) {
    show(5);
    $('finish-error').textContent = error.message;
    $('finish').disabled = false;
    $('finish').textContent = 'Finish setup';
    $('finish').classList.remove('completing');
  }
};

function renderPreparation(data) {
  if (step !== 6) return;
  const download = data.download;
  const failed = data.state === 'error' || (data.ready && data.cleanup && data.cleanupStatus === false);
  const downloading = download?.state === 'downloading';
  const benchmark = data.benchmarkProgress;
  $('preparation-title').textContent = failed ? 'Preparation paused' : downloading ? 'Downloading model' : benchmark ? 'Benchmarking your computer' : 'Preparing your models';
  $('preparation-description').textContent = failed ? 'Retry to finish setup.' : downloading ? 'Keep Yapper open while the model downloads.' : benchmark || (data.ready ? 'Loading the cleanup model…' : 'Loading the speech engine…');
  $('preparation-model').textContent = download?.name || (data.ready ? 'S1-mini cleanup' : 'Speech engine');
  const percent = download?.total > 0 ? Math.min(100, download.received / download.total * 100) : null;
  const bar = $('preparation-bar');
  if (percent === null) bar.removeAttribute('value');
  else bar.value = percent;
  bar.hidden = failed;
  $('preparation-percent').textContent = percent === null ? '' : `${Math.floor(percent)}%`;
  const mb = bytes => `${(bytes / 1000000).toFixed(1)} MB`;
  $('preparation-size').textContent = download ? `${mb(download.received)} / ${download.total ? mb(download.total) : 'Calculating size…'}` : '';
  const remaining = download?.total && download.speed > 0 ? Math.ceil(Math.max(0, download.total - download.received) / download.speed) : null;
  const eta = remaining === null ? '' : remaining >= 60 ? ` · ${Math.floor(remaining / 60)}m ${remaining % 60}s left` : ` · ${remaining}s left`;
  $('preparation-speed').textContent = downloading && download.speed > 0 ? `${mb(download.speed)}/s${eta}` : '';
  $('preparation-error').textContent = failed ? data.cleanupError || data.error || 'Could not prepare the model.' : '';
  $('retry-preparation').hidden = !failed;
}

$('retry-preparation').onclick = () => window.yapper.retrySetup().catch(error => $('preparation-error').textContent = error.message);
window.yapper.onStatus(renderPreparation);
if (location.hash === '#preparing') {
  show(6);
  window.yapper.snapshot().then(renderPreparation);
}
window.addEventListener('pagehide', stopMicrophone);
