const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('yapper', {
  onSound: callback => ipcRenderer.on('yapper:sound', (_, name) => callback(name)),
  onMeter: callback => ipcRenderer.on('yapper:meter', (_, levels) => callback(levels)),
  onDockPreview: callback => ipcRenderer.on('dock-preview', (_, dock) => callback(dock)),
  onOsdMenuData: callback => ipcRenderer.on('yapper:osd-menu-data', (_, data) => callback(data)),
  osdMenuAction: (action, value) => ipcRenderer.send('yapper:osd-menu-action', action, value),
  onOsdMicState: callback => ipcRenderer.on('yapper:osd-mic-state', (_, open) => callback(open)),
  onOsdLanguageState: callback => ipcRenderer.on('yapper:osd-language-state', (_, open) => callback(open)),
  osdMenuPointer: state => ipcRenderer.send('yapper:osd-menu-pointer', state),
  osdDrag: phase => ipcRenderer.send('yapper:osd-drag', phase),
  library: (action, value) => ipcRenderer.invoke('library', action, value),
  historyBackup: action => ipcRenderer.invoke('history:backup', action),
  onLibrary: callback => ipcRenderer.on('library-changed', () => callback()),
  onSettingsRestored: callback => ipcRenderer.on('yapper:settings-restored', () => callback()),
  onNavigate: callback => ipcRenderer.on('navigate', (_, page) => callback(page)),
  snapshot: () => ipcRenderer.invoke('yapper:snapshot'),
  finishSetup: choice => ipcRenderer.invoke('setup:complete', choice),
  retrySetup: () => ipcRenderer.invoke('setup:retry'),
  tutorialPending: () => ipcRenderer.invoke('tutorial:pending'),
  tutorialHighlightBar: active => ipcRenderer.send('tutorial:highlight-bar', active),
  onTutorialHighlight: callback => ipcRenderer.on('tutorial:highlight', (_, active) => callback(active)),
  onTutorialBarOpened: callback => ipcRenderer.on('tutorial:bar-opened', callback),
  profileName: value => ipcRenderer.invoke('yapper:profile-name', value),
  chooseModel: model => ipcRenderer.invoke('yapper:choose-model', model),
  chooseWorkspace: () => ipcRenderer.invoke('yapper:choose-workspace'),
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
