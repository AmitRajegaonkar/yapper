(() => {
  const element = id => document.getElementById(id);
  const dialog = element('tutorial-dialog');
  let step = 0;
  let engine = {};

  function binding(group) {
    return engine.shortcuts?.[group]?.[0] || (group === 'hold' ? engine.hotkey : null);
  }

  function keyText(group) {
    const key = binding(group);
    return key && key !== 'none' ? shortcutLabel(key) : '';
  }

  function pages() {
    const hold = keyText('hold');
    const toggle = keyText('toggle');
    const enter = keyText('enter');
    return [
      { title: 'Your voice, wherever you type', description: 'Click any text field in an app, then use your dictation shortcut. Yapper turns your speech into text and inserts it where you are typing.' },
      { title: 'Try your first dictation', description: hold ? `Click the practice field, hold ${hold}, speak, and release when you finish.` : toggle ? `Click the practice field, press ${toggle} to start, speak, then press it again to stop.` : 'Assign a dictation shortcut in Settings → Shortcuts to start speaking.', keys: [hold || toggle], practice: true },
      { title: 'Dictate hands-free', description: binding('toggle') === 'double_ctrl_l' ? 'Tap Left Ctrl twice quickly to start dictation. Double-tap it again to stop.' : toggle ? `Press ${toggle} once to start dictation. Press it again when you finish.` : 'You can assign a hands-free shortcut in Settings → Shortcuts. Press it once to start recording and again to stop.', keys: [toggle] },
      { title: 'Use the floating bar', description: 'The small floating pill shows when Yapper is listening. Hover to see your shortcut, and right-click for microphone, language, transcript history and paste-last-transcript actions.' },
      { title: 'Make Yapper work for you', description: `Find your past dictations in Home, track your activity in Insights, and save personal words or snippets. Adjust shortcuts, microphone and writing style in Settings.${enter ? `\nPress ${enter} to send Enter in the focused app.` : '\nYou can also assign a Press Enter shortcut to send messages faster.'}`, keys: [enter] },
    ];
  }

  function render() {
    const lessons = pages();
    const lesson = lessons[step];
    element('tutorial-step').textContent = `Step ${step + 1} of ${lessons.length}`;
    element('tutorial-progress').style.width = `${(step + 1) / lessons.length * 100}%`;
    element('tutorial-title').textContent = lesson.title;
    element('tutorial-description').textContent = lesson.description;
    const keys = element('tutorial-keys');
    keys.replaceChildren(...(lesson.keys || []).filter(Boolean).map(value => {
      const key = document.createElement('kbd');
      key.textContent = value;
      return key;
    }));
    keys.hidden = keys.childElementCount === 0;
    element('tutorial-practice').hidden = !lesson.practice;
    element('tutorial-back').disabled = step === 0;
    element('tutorial-next').textContent = step === lessons.length - 1 ? 'Finish' : 'Continue';
    element('tutorial-engine').textContent = engine.state === 'recording' ? 'Listening…' : engine.state === 'error' ? 'Speech engine unavailable. Check Settings → System.' : !engine.ready ? 'Preparing your speech model… You can continue the tutorial while it loads.' : engine.state === 'idle' ? 'Ready to dictate' : 'Processing your speech…';
  }

  async function open() {
    if (dialog.open) return;
    engine = await window.yapper.snapshot();
    step = 0;
    element('tutorial-input').value = '';
    render();
    dialog.showModal();
  }

  function move(direction) {
    if (step + direction >= pages().length) { dialog.close(); return; }
    step = Math.max(0, step + direction);
    render();
    if (pages()[step].practice) element('tutorial-input').focus();
  }

  element('open-tutorial').onclick = () => open().catch(console.error);
  element('tutorial-close').onclick = () => dialog.close();
  element('tutorial-back').onclick = () => move(-1);
  element('tutorial-next').onclick = () => move(1);
  window.yapper.onStatus(status => {
    engine = status;
    if (dialog.open) render();
  });
  window.yapper.tutorialPending().then(pending => { if (pending) return open(); }).catch(console.error);
})();
