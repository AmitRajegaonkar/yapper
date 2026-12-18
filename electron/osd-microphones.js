window.yapper.onOsdMenuData(data => {
  const list = document.getElementById('choices');
  list.replaceChildren();
  for (const device of [{name:null,hostapi:null,label:'System default'},...(data.devices||[])]) {
    const button = document.createElement('button');
    button.textContent = device.label || device.name;
    button.title = button.textContent;
    button.classList.toggle('selected',device.name == null ? data.selected == null :
      data.selected?.name === device.name && data.selected?.hostapi === device.hostapi);
    button.addEventListener('click',()=>window.yapper.osdMenuAction('microphone-select',
      device.name == null ? null : {name:device.name,hostapi:device.hostapi}));
    list.append(button);
  }
});
document.addEventListener('mouseenter', () => window.yapper.osdMenuPointer('enter'));
document.addEventListener('mouseleave', () => window.yapper.osdMenuPointer('leave'));
window.addEventListener('keydown', event => {
  if (event.key === 'Escape') window.yapper.osdMenuAction('microphone-close');
});
requestAnimationFrame(() => requestAnimationFrame(() => document.body.classList.add('ready')));
