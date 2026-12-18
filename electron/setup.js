const $ = id => document.getElementById(id);
const steps = ['permission','mic-test','shortcut-test','language-step'];
const titles = ['Allow microphone access','Test your microphone','Test your shortcut','Choose your language'];
const descriptions = [
  'Yapper needs your microphone to transcribe speech. Audio stays on your computer.',
  'Speak normally and check that the purple bars respond.',
  'Press the selected key to confirm that your keyboard sends it.',
  'English uses Moonshine. Hinglish uses the bundled Whisper Tiny Hinglish V2 int8 model.',
];
let step = 0, stream, audioContext, analyser, sample, meterTimer, selectedLanguage = 'english';
function show(index) {
  step = index;
  steps.forEach((id, i) => $(id).hidden = i !== index);
  $('title').textContent = titles[index];
  $('description').textContent = descriptions[index];
  $('progress').textContent = `Step ${index + 1} of 4`;
  $('back').hidden = index === 0;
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
    await new Promise(resolve => setTimeout(resolve, 180));
    await window.yapper.finishSetup({language:selectedLanguage, hotkey:$('shortcut').value, microphoneLabel});
  }
  catch (error) {
    $('finish-error').textContent = error.message;
    $('finish').disabled = false;
    $('finish').textContent = 'Finish setup';
    $('finish').classList.remove('completing');
  }
};
window.addEventListener('pagehide', stopMicrophone);
