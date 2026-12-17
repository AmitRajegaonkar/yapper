const { app, BrowserWindow, clipboard, dialog, ipcMain, Menu, nativeImage, screen, session, Tray } = require('electron');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const readline = require('node:readline');

const root = path.resolve(__dirname, '..');
const appIcon = path.join(root, 'assets', 'yapper-custom-icon.ico');
let bridge;
let overlay;
let settings;
let setup;
let firstRun = false;
let pendingMicLabel = '';
let history;
let keepHistory = true;
let sounds = false;
let transcriptCard;
let lastTranscript = null;
let cardTimer;
let tray;
let quitting = false;
let restartPending = false;
let showBar = true;
let dockGuides = [];
let barDock = 'bottom';
let barDisplayId = null;
let placingOverlay = false;
let savePositionTimer;
let status = { state: 'loading', ready: false, model: 'moonshine', language: 'english', modelPath: null, device: '', deviceSetting: 'auto', hotkey: 'ctrl_l', postroll: 0.4, cleanup: false, cleanupStatus: null, cleanupError: '', tone: 'auto', vocabulary: [], corrections: {}, devices: [], selected: null, preview: '', previewState: 'idle', previewError: '', timing: null, error: '' };

function send(command) {
  if (bridge && !bridge.killed && bridge.stdin.writable) {
    try {
      bridge.stdin.write(JSON.stringify(command) + '\n');
      return true;
    } catch (error) {
      console.error('Could not send speech engine command:', error);
    }
  }
  return false;
}

function broadcast() {
  status.dock = barDock;
  resizeOverlay();
  for (const win of [overlay, settings]) {
    if (win && !win.isDestroyed()) win.webContents.send('yapper:status', status);
  }
  updateTray();
}

function handleEvent(event) {
  if (event.type === 'meter') {
    if (showBar && status.state === 'listening' && overlay && !overlay.isDestroyed()) {
      overlay.webContents.send('yapper:meter', event.levels);
    }
    return;
  }
  switch (event.type) {
    case 'ready':
      status = { ...status, ready: event.ok, model: event.model, language: ['tiny', 'base'].includes(event.model) ? 'hinglish' : 'english', modelPath: event.model_path || null, device: event.device || '', deviceSetting: event.device_setting || 'auto', hotkey: event.hotkey, postroll: event.postroll, cleanup: event.cleanup, tone: event.tone, vocabulary: event.vocabulary, corrections: event.corrections, state: event.ok ? 'idle' : 'error', error: event.error || '' };
      if (event.ok) send({ command: 'microphones' });
      break;
    case 'state': status.state = event.state; if (event.state === 'error') status.error = event.error || 'Speech engine error'; break;
    case 'microphones':
      status.devices = event.devices; status.selected = event.selected;
      if (pendingMicLabel) {
        const label = pendingMicLabel.toLowerCase();
        const matches = event.devices.filter(device => {
          const name = (device.label || device.name).toLowerCase();
          return name.length > 3 && label.includes(name);
        });
        if (matches.length === 1) send({command: 'microphone', device: {name: matches[0].name, hostapi: matches[0].hostapi}});
        else status.error = 'Select your microphone in Settings to use the device you tested.';
        pendingMicLabel = '';
      }
      break;
    case 'microphone': status.selected = event.selected; status.error = ''; break;
    case 'cleanup': status.cleanup = event.enabled; status.error = ''; break;
    case 'cleanup_status': status.cleanupStatus = event.ok; status.cleanupError = event.error || ''; break;
    case 'tone': status.tone = event.tone; status.preview = ''; status.previewState = 'idle'; status.previewError = ''; status.error = ''; break;
    case 'device_setting': status.deviceSetting = event.mode; status.error = ''; break;
    case 'postroll': status.postroll = event.seconds; status.error = ''; break;
    case 'device_changing': restartPending = true; status.deviceSetting = event.mode; status.ready = false; status.state = 'loading'; status.device = ''; status.timing = null; status.error = ''; break;
    case 'model_changing': restartPending = true; status.model = event.model; status.language = ['tiny','base'].includes(event.model) ? 'hinglish' : 'english'; status.modelPath = event.model_path; status.ready = false; status.state = 'loading'; status.device = ''; status.timing = null; status.error = ''; break;
    case 'language_changing': restartPending = true; status.language = event.language; status.model = event.model; status.modelPath = null; status.ready = false; status.state = 'loading'; status.error = ''; break;
    case 'language': status.language = event.language; status.error = ''; break;
    case 'model': status.model = event.model; status.language = ['tiny','base'].includes(event.model) ? 'hinglish' : 'english'; status.modelPath = event.model_path; status.error = ''; break;
    case 'cleanup_preview':
      if (event.tone === status.tone) {
        status.preview = event.text; status.previewState = 'done'; status.previewError = ''; status.error = '';
      }
      break;
    case 'timing': status.timing = event; break;
    case 'transcript':
      lastTranscript = { text: event.text, pasted: !!event.pasted, reason: event.reason || '' };
      if (sounds) require('electron').shell.beep();
      if (keepHistory) {
        try {
          history.add(event.text, event.seconds);
          settings?.webContents.send('library-changed');
        } catch { status.error = 'Could not save dictation history.'; }
      }
      if (event.pasted) {
        clearTimeout(cardTimer);
        if (transcriptCard && !transcriptCard.isDestroyed()) transcriptCard.hide();
      } else {
        // Keep the complete dictation available when focus changed or paste failed.
        clipboard.writeText(event.text);
        showTranscriptCard();
      }
      break;
    case 'vocabulary': status.vocabulary = event.terms; status.error = ''; break;
    case 'corrections': status.corrections = event.rules; status.error = ''; break;
    case 'hotkey': status.hotkey = event.key; status.error = ''; break;
    case 'command_error':
      status.error = event.message;
      if (event.command === 'cleanup_preview') { status.previewState = 'error'; status.previewError = event.message; }
      break;
  }
  broadcast();
}

function startBridge() {
  const venvPython = process.platform === 'win32'
    ? path.join(root, '.venv', 'Scripts', 'python.exe')
    : path.join(root, '.venv', 'bin', 'python');
  const python = process.env.YAPPER_PYTHON || (fs.existsSync(venvPython) ? venvPython : 'python');
  const env = { ...process.env, PYTHONIOENCODING: 'utf-8' };
  delete env.YAPPER_DEVICE;
  delete env.YAPPER_CLEANUP;
  delete env.YAPPER_MODEL;
  delete env.YAPPER_PRECISION;
  bridge = spawn(python, [path.join(root, 'run.py'), '--bridge'], {
    cwd: root,
    windowsHide: true,
    stdio: ['pipe', 'pipe', 'pipe'],
    env,
  });
  bridge.on('error', (error) => {
    status = { ...status, ready: false, state: 'error', error: error.message };
    broadcast();
  });
  bridge.on('exit', (code) => {
    if (restartPending && !quitting) {
      restartPending = false;
      startBridge();
      return;
    }
    if (!quitting) {
      status = { ...status, ready: false, state: 'error', error: `Speech engine stopped (${code}). Restart Yapper.` };
      if (status.previewState === 'running') {
        status.previewState = 'error';
        status.previewError = 'The speech engine stopped before preview finished.';
      }
      broadcast();
    }
  });
  readline.createInterface({ input: bridge.stdout }).on('line', (line) => {
    if (line.startsWith('YAPPER_EVENT:')) {
      try { handleEvent(JSON.parse(line.slice('YAPPER_EVENT:'.length))); }
      catch (error) { console.error('Invalid bridge event:', error); }
    } else if (line) {
      console.log(line);
    }
  });
  readline.createInterface({ input: bridge.stderr }).on('line', (line) => console.error(line));
}

function dockPosition(area, dock, width, height) {
  if (dock === 'left') return [area.x + 16, Math.round(area.y + (area.height - height) / 2)];
  if (dock === 'right') return [area.x + area.width - width - 16, Math.round(area.y + (area.height - height) / 2)];
  return [Math.round(area.x + (area.width - width) / 2), area.y + area.height - height - 18];
}

function positionOverlay() {
  if (!overlay || overlay.isDestroyed()) return;
  clearTimeout(savePositionTimer);
  const display = screen.getAllDisplays().find(item => item.id === barDisplayId) || screen.getPrimaryDisplay();
  const [width, height] = overlay.getSize();
  const [x, y] = dockPosition(display.workArea, barDock, width, height);
  placingOverlay = true;
  overlay.setPosition(x, y);
  placingOverlay = false;
}

function resizeOverlay() {
  if (!overlay || overlay.isDestroyed()) return;
  const active = status.ready && ['listening', 'processing'].includes(status.state);
  // Keep the native window large enough for Windows while shrinking the visible pill.
  const size = barDock === 'bottom' ? [active ? 72 : 48, 32] : [32, active ? 72 : 48];
  if (overlay.getSize().every((value, index) => value === size[index])) return;
  placingOverlay = true;
  overlay.setSize(...size);
  placingOverlay = false;
  positionOverlay();
}

function showDockGuides() {
  if (dockGuides.length || !showBar) return;
  for (const display of screen.getAllDisplays()) {
    const guide = new BrowserWindow({
      ...display.bounds, frame: false, transparent: true, focusable: false,
      skipTaskbar: true, resizable: false, show: false, alwaysOnTop: true,
      webPreferences: { contextIsolation: true, nodeIntegration: false },
    });
    guide.setIgnoreMouseEvents(true);
    guide.loadFile(path.join(__dirname, 'dock-guide.html')).then(() => {
      if (!guide.isDestroyed() && dockGuides.includes(guide)) {
        guide.showInactive();
        overlay.moveTop();
      }
    }).catch(error => console.error('Could not show dock targets:', error));
    dockGuides.push(guide);
  }
  overlay.moveTop();
}

function hideDockGuides() {
  for (const guide of dockGuides) if (!guide.isDestroyed()) guide.destroy();
  dockGuides = [];
}

function uiPath() { return path.join(app.getPath('userData'), 'ui.json'); }

function saveUi() {
  try { fs.writeFileSync(uiPath(), JSON.stringify({ showBar, barDock, barDisplayId, keepHistory, sounds })); }
  catch (error) { console.error('Could not save bar position:', error); }
}

function loadUi() {
  try {
    const saved = JSON.parse(fs.readFileSync(uiPath(), 'utf8'));
    showBar = saved.showBar !== false;
    keepHistory = saved.keepHistory !== false;
    sounds = !!saved.sounds;
    if (['bottom', 'left', 'right'].includes(saved.barDock)) barDock = saved.barDock;
    if (Number.isInteger(saved.barDisplayId)) barDisplayId = saved.barDisplayId;
  } catch { /* defaults on first run */ }
}

function createOverlay() {
  overlay = new BrowserWindow({
    width: 72, height: 32, frame: false, transparent: true, resizable: false,
    focusable: false, skipTaskbar: true, alwaysOnTop: true, hasShadow: false,
    show: false, webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, nodeIntegration: false },
  });
  overlay.loadFile(path.join(__dirname, 'overlay.html'));
  overlay.webContents.on('did-finish-load', broadcast);
  overlay.on('will-move', () => showDockGuides());
  overlay.on('moved', () => {
    if (placingOverlay) return;
    const bounds = overlay.getBounds();
    const currentDisplay = screen.getAllDisplays().find(item => item.id === barDisplayId) || screen.getPrimaryDisplay();
    const [homeX, homeY] = dockPosition(currentDisplay.workArea, barDock, bounds.width, bounds.height);
    if (Math.abs(bounds.x - homeX) <= 1 && Math.abs(bounds.y - homeY) <= 1) {
      clearTimeout(savePositionTimer);
      hideDockGuides();
      return;
    }
    clearTimeout(savePositionTimer);
    savePositionTimer = setTimeout(() => {
      const bounds = overlay.getBounds();
      const center = { x: bounds.x + bounds.width / 2, y: bounds.y + bounds.height / 2 };
      const candidates = screen.getAllDisplays().flatMap(display =>
        ['bottom', 'left', 'right'].map(dock => {
          const [x, y] = dockPosition(display.workArea, dock, bounds.width, bounds.height);
          return { display, dock, distance: (center.x - x - bounds.width / 2) ** 2 +
            (center.y - y - bounds.height / 2) ** 2 };
        }));
      const closest = candidates.sort((a, b) => a.distance - b.distance)[0];
      barDock = closest.dock;
      barDisplayId = closest.display.id;
      broadcast();
      positionOverlay();
      saveUi();
      hideDockGuides();
    }, 180);
  });
  positionOverlay();
  if (showBar) overlay.showInactive();
}

function positionTranscriptCard() {
  if (!transcriptCard || transcriptCard.isDestroyed()) return;
  const display = overlay && !overlay.isDestroyed()
    ? screen.getDisplayMatching(overlay.getBounds()) : screen.getPrimaryDisplay();
  const area = display.workArea;
  const [width, height] = transcriptCard.getSize();
  const bar = overlay && !overlay.isDestroyed() ? overlay.getBounds() : null;
  const center = bar ? bar.x + bar.width / 2 : area.x + area.width / 2;
  const x = Math.max(area.x + 8, Math.min(Math.round(center - width / 2), area.x + area.width - width - 8));
  const above = bar && bar.y - height - 12 >= area.y + 8;
  const y = above ? bar.y - height - 12 : area.y + area.height - height - 16;
  transcriptCard.setPosition(x, y);
}

function showTranscriptCard() {
  if (!lastTranscript) return;
  clearTimeout(cardTimer);
  if (!transcriptCard || transcriptCard.isDestroyed()) {
    transcriptCard = new BrowserWindow({
      width: 470, height: 220, frame: false, transparent: true, resizable: false,
      focusable: true, skipTaskbar: true, alwaysOnTop: true, hasShadow: false, show: false,
      webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, nodeIntegration: false },
    });
    transcriptCard.loadFile(path.join(__dirname, 'transcript.html'));
    transcriptCard.webContents.on('did-finish-load', () => {
      transcriptCard.webContents.send('yapper:transcript', lastTranscript);
    });
    transcriptCard.on('closed', () => { transcriptCard = null; });
  } else {
    transcriptCard.webContents.send('yapper:transcript', lastTranscript);
  }
  positionTranscriptCard();
  transcriptCard.showInactive();
}

function openSettings(page = 'general') {
  if (firstRun) { openSetup(); return; }
  if (typeof page !== 'string') page = 'general';
  if (settings && !settings.isDestroyed()) {
    settings.webContents.send('navigate', page);
    settings.show(); settings.focus(); return;
  }
  settings = new BrowserWindow({
    width: 1180, height: 810, minWidth: 820, minHeight: 590,
    title: 'Yapper', icon: appIcon, backgroundColor: '#0b0b0b', autoHideMenuBar: true,
    webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, nodeIntegration: false },
  });
  settings.loadFile(path.join(__dirname, 'settings.html'), {hash: page});
  settings.webContents.on('did-finish-load', () => { broadcast(); send({ command: 'microphones' }); });
  settings.on('closed', () => { settings = null; });
}

function openSetup() {
  if (setup && !setup.isDestroyed()) { setup.show(); setup.focus(); return; }
  setup = new BrowserWindow({
    width: 860, height: 590, minWidth: 760, minHeight: 510,
    title: 'Set up Yapper', icon: appIcon, backgroundColor: '#f9f8e9', autoHideMenuBar: true,
    webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, nodeIntegration: false },
  });
  setup.loadFile(path.join(__dirname, 'setup.html'));
  setup.on('closed', () => { setup = null; });
}

function updateTray() {
  if (!tray) return;
  tray.setToolTip(`Yapper — ${status.ready ? status.state : 'starting'} — ${status.model}`);
  tray.setContextMenu(Menu.buildFromTemplate([
    { label: 'Open Yapper', click: () => openSettings('home') },
    { label: 'Open Settings', click: () => openSettings() },
    { label: 'Copy Last Transcript', enabled: !!lastTranscript, click: () => {
      if (lastTranscript) clipboard.writeText(lastTranscript.text);
    } },
    { label: 'Show Flow Bar', type: 'checkbox', checked: showBar, click: (item) => {
      showBar = item.checked;
      if (!showBar) hideDockGuides();
      if (overlay && !overlay.isDestroyed()) {
        if (showBar) overlay.showInactive(); else overlay.hide();
      }
      saveUi();
      settings?.webContents.send('library-changed');
    } },
    { label: 'Reset Bar Position', click: () => {
      barDock = 'bottom'; barDisplayId = null; broadcast(); positionOverlay(); saveUi();
    } },
    { type: 'separator' },
    { label: `Shortcut: ${status.hotkey}`, enabled: false },
    { label: `Model: ${status.model}`, enabled: false },
    { type: 'separator' },
    { label: 'Quit Yapper', click: () => app.quit() },
  ]));
}

if (process.env.YAPPER_ELECTRON_USER_DATA) {
  fs.mkdirSync(process.env.YAPPER_ELECTRON_USER_DATA, { recursive: true });
  app.setPath('userData', process.env.YAPPER_ELECTRON_USER_DATA);
}

if (!app.requestSingleInstanceLock()) app.quit();
else app.on('second-instance', () => openSettings('home'));

app.whenReady().then(() => {
  app.setAppUserModelId('com.amitrajegaonkar.yapper');
  firstRun = !fs.existsSync(path.join(app.getPath('home'), '.yapper', 'config.json'));
  session.defaultSession.setPermissionRequestHandler((contents, permission, callback) => {
    callback(permission === 'media' && contents === setup?.webContents);
  });
  session.defaultSession.setPermissionCheckHandler((contents, permission) =>
    permission === 'media' && contents === setup?.webContents);
  loadUi();
  try { history = require('./history')(path.join(app.getPath('userData'), 'dictations.sqlite')); }
  catch (err) { console.error('History unavailable', err); }
  const icon = nativeImage.createFromPath(appIcon);
  if (icon.isEmpty()) throw new Error(`Could not load application icon: ${appIcon}`);
  tray = new Tray(icon);
  tray.on('click', () => openSettings('home'));
  if (!firstRun) createOverlay();
  if (firstRun) openSetup();
  updateTray();
  if (!firstRun) startBridge();
  screen.on('display-metrics-changed', positionOverlay);
});

app.on('window-all-closed', () => {});

ipcMain.handle('yapper:snapshot', () => status);
ipcMain.handle('setup:complete', (event, choice) => {
  if (!firstRun || event.sender !== setup?.webContents) throw Error('Setup is not active');
  if (!['english', 'hinglish'].includes(choice?.language)) throw Error('Choose English or Hinglish');
  if (!['ctrl_l', 'ctrl_r', 'alt_l', 'alt_r', 'f8', 'f9', 'pause', 'scroll_lock'].includes(choice?.hotkey)) throw Error('Choose a supported shortcut');
  const configFile = path.join(app.getPath('home'), '.yapper', 'config.json');
  fs.mkdirSync(path.dirname(configFile), { recursive: true });
  fs.writeFileSync(configFile, JSON.stringify({version: 2, model: choice.language === 'hinglish' ? 'tiny' : 'moonshine', precision: 'int8', hotkey: choice.hotkey}, null, 2));
  pendingMicLabel = typeof choice.microphoneLabel === 'string' ? choice.microphoneLabel : '';
  firstRun = false;
  setup.close();
  createOverlay();
  startBridge();
});
ipcMain.handle('yapper:choose-model', async (event, model) => {
  if (event.sender !== settings?.webContents) throw Error('Invalid window');
  if (!['local-moonshine', 'local-whisper-gguf', 'local-whisper-ct2'].includes(model)) throw Error('Unsupported model type');
  const folder = model === 'local-whisper-ct2';
  const result = await dialog.showOpenDialog(settings, {
    title: folder ? 'Choose a CTranslate2 Whisper model folder' : 'Choose a speech GGUF model',
    properties: [folder ? 'openDirectory' : 'openFile'],
    ...(!folder ? { filters: [{ name: 'GGUF speech model', extensions: ['gguf'] }] } : {}),
  });
  return result.canceled ? null : result.filePaths[0];
});
const loginArgs = app.isPackaged ? ['--background'] : [__dirname, '--background'];
ipcMain.handle('library', (event, action, value) => {
  if (event.sender !== settings?.webContents) throw Error('Invalid window');
  if (action === 'delete') {
    history.remove(value);
    lastTranscript = null;
    transcriptCard?.hide();
    updateTray();
  } else if (action === 'bar') {
    showBar = !!value;
    if (showBar) overlay.showInactive(); else overlay.hide();
    updateTray();
  } else if (action === 'save') keepHistory = !!value;
  else if (action === 'sounds') sounds = !!value;
  else if (action === 'login') app.setLoginItemSettings({openAtLogin: !!value, args: loginArgs});
  else if (action === 'copy') return clipboard.writeText(String(value));
  else if (action === 'read') return {
    ...(history?.read(value) ?? {rows:[],days:[],unavailable:true}), showBar, keepHistory, sounds,
    login: process.platform === 'win32' && app.getLoginItemSettings({args: loginArgs}).openAtLogin
  };
  saveUi();
});
ipcMain.on('yapper:copy-transcript', () => {
  if (lastTranscript) clipboard.writeText(lastTranscript.text);
  if (transcriptCard && !transcriptCard.isDestroyed()) {
    transcriptCard.webContents.send('yapper:copied');
  }
});
ipcMain.on('yapper:dismiss-transcript', () => {
  clearTimeout(cardTimer);
  if (transcriptCard && !transcriptCard.isDestroyed()) transcriptCard.hide();
});
ipcMain.on('yapper:command', (_event, command) => {
  if (!command || !['microphones', 'microphone', 'cleanup', 'tone', 'device', 'model', 'language', 'postroll', 'cleanup_preview', 'vocabulary', 'corrections', 'hotkey'].includes(command.command)) return;
  if (command.command === 'cleanup_preview') {
    status.previewState = 'running';
    status.preview = '';
    status.previewError = '';
    broadcast();
  }
  if (!send(command)) {
    status.error = 'The speech engine is not running.';
    if (command.command === 'cleanup_preview') {
      status.previewState = 'error';
      status.previewError = status.error;
    }
    broadcast();
  }
});

app.on('before-quit', () => {
  quitting = true;
  hideDockGuides();
  history?.close();
  send({ command: 'quit' });
  setTimeout(() => { if (bridge && !bridge.killed) bridge.kill(); }, 1500).unref();
});
