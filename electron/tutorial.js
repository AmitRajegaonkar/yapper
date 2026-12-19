(() => {
  const element = id => document.getElementById(id);
  const dialog = element('tutorial-dialog');
  let step = 0;
  let engine = {};
  let feedback = '';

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
      { title: 'Try your first dictation', description: hold ? `Click the practice field, hold ${hold}, speak the sentence below, and release when you finish.` : 'Assign a push-to-talk shortcut in Settings → Shortcuts to start speaking.', keys: [hold], practice: true, example: 'I’m ready to use Yapper.' },
      { title: 'Dictate hands-free', description: binding('toggle') === 'double_ctrl_l' ? 'Click the practice field and tap Left Ctrl twice quickly. Say the sentence, then double-tap Left Ctrl again to stop.' : toggle ? `Click the practice field and press ${toggle} to start. Say the sentence, then press it again to stop.` : 'Assign a hands-free shortcut in Settings → Shortcuts to try this exercise.', keys: [toggle], practice: true, example: 'I can dictate without holding a key.' },
      { title: 'Use the floating bar', description: 'Find the highlighted pill at the edge of your screen. Right-click it to open the microphone, language and transcript controls.', bar: true },
      { title: 'Send Enter with a shortcut', description: enter ? `Click at the end of the text below and press ${enter}. Watch the cursor move to the next line.` : 'Assign Press Enter in Settings → Shortcuts to try sending a new line.', keys: [enter], practice: true, enter: true, example: 'Ready to send my message.' },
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
    element('tutorial-bar-demo').hidden = !lesson.bar;
    element('tutorial-example').textContent = lesson.example || '';
    element('tutorial-engine').hidden = !!lesson.enter;
    element('tutorial-feedback').textContent = feedback;
    element('tutorial-back').disabled = step === 0;
    element('tutorial-next').textContent = step === lessons.length - 1 ? 'Finish' : 'Continue';
    element('tutorial-engine').textContent = engine.state === 'listening' ? 'Listening…' : engine.state === 'error' ? 'Speech engine unavailable. Check Settings → System.' : !engine.ready ? 'Preparing your speech model… You can continue the tutorial while it loads.' : engine.state === 'idle' ? 'Ready to dictate' : 'Processing your speech…';
  }

  function prepareExercise() {
    const lesson = pages()[step];
    feedback = '';
    element('tutorial-input').value = lesson.enter ? lesson.example : '';
    window.yapper.tutorialHighlightBar(!!lesson.bar);
    render();
    if (lesson.practice) {
      const input = element('tutorial-input');
      input.focus();
      input.setSelectionRange(input.value.length, input.value.length);
    }
  }

  async function open() {
    if (dialog.open) return;
    engine = await window.yapper.snapshot();
    step = 0;
    render();
    dialog.showModal();
    prepareExercise();
  }

  function move(direction) {
    if (step + direction >= pages().length) { dialog.close(); return; }
    step = Math.max(0, step + direction);
    prepareExercise();
  }

  element('open-tutorial').onclick = () => open().catch(console.error);
  element('tutorial-close').onclick = () => dialog.close();
  element('tutorial-back').onclick = () => move(-1);
  element('tutorial-next').onclick = () => move(1);
  dialog.addEventListener('close', () => window.yapper.tutorialHighlightBar(false));
  element('tutorial-input').addEventListener('input', event => {
    const lesson = pages()[step];
    if (lesson.enter && event.target.value.includes('\n')) feedback = 'Nice! Your Enter shortcut inserted a new line.';
    else if (!lesson.enter && event.target.value.trim()) feedback = 'Your practice text is here. Continue when you’re ready.';
    element('tutorial-feedback').textContent = feedback;
  });
  window.yapper.onTutorialBarOpened(() => {
    if (dialog.open && pages()[step].bar) {
      feedback = 'You opened the floating bar menu. Explore it, then continue.';
      render();
    }
  });
  window.yapper.onStatus(status => {
    engine = status;
    if (dialog.open) render();
    else if (status.ready) window.yapper.tutorialPending().then(pending => { if (pending) return open(); }).catch(console.error);
  });
  window.yapper.tutorialPending().then(pending => { if (pending) return open(); }).catch(console.error);
})();
