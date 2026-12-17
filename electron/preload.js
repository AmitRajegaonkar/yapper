const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('yapper', {
  onMeter: callback => ipcRenderer.on('yapper:meter', (_, levels) => callback(levels)),
  library: (action, value) => ipcRenderer.invoke('library', action, value),
  onLibrary: callback => ipcRenderer.on('library-changed', () => callback()),
  onNavigate: callback => ipcRenderer.on('navigate', (_, page) => callback(page)),
  snapshot: () => ipcRenderer.invoke('yapper:snapshot'),
  finishSetup: choice => ipcRenderer.invoke('setup:complete', choice),
  chooseModel: model => ipcRenderer.invoke('yapper:choose-model', model),
  command: (value) => ipcRenderer.send('yapper:command', value),
  onStatus: (callback) => {
    const listener = (_event, value) => callback(value);
    ipcRenderer.on('yapper:status', listener);
    return () => ipcRenderer.removeListener('yapper:status', listener);
  },
  onTranscript: (callback) => {
    const listener = (_event, value) => callback(value);
    ipcRenderer.on('yapper:transcript', listener);
    return () => ipcRenderer.removeListener('yapper:transcript', listener);
  },
  onCopied: (callback) => {
    const listener = () => callback();
    ipcRenderer.on('yapper:copied', listener);
    return () => ipcRenderer.removeListener('yapper:copied', listener);
  },
  copyTranscript: () => ipcRenderer.send('yapper:copy-transcript'),
  dismissTranscript: () => ipcRenderer.send('yapper:dismiss-transcript'),
});
