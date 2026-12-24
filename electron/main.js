const { app, BrowserWindow, clipboard, dialog, ipcMain, Menu, nativeImage, screen, session, Tray } = require('electron');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const readline = require('node:readline');

const root = path.resolve(__dirname, '..');
const appIcon = path.join(root, 'assets', 'yapper-custom-icon.ico');
let bridge;
let overlay;
let overlayDrag;
let settings;
let setup;
let firstRun = false;
let setupPreparing = false;
let tutorialPending = false;
let tutorialHighlight = false;
let pendingMicLabel = '';
let history;
let keepHistory = true;
let sounds = true;
let transcriptCard;
let lastTranscript = null;
let cardTimer;
let tray;
let quitting = false;
let restartPending = false;
let showBar = true;
let dockGuides = [];
let osdMenu;
let osdMicMenu;
let osdLanguageMenu;
let menuLeaveTimer;
let menuTimer;
let lastMenuRequest = 0;
let hideUntil = 0;
let hideTimer;
let dockPreview = null;
let barDock = 'bottom';
let barDisplayId = null;
let placingOverlay = false;
let savePositionTimer;
let monitorFollowTimer;
let status = { state: 'loading', ready: false, model: 'cohere-nano', language: 'english', modelPath: null, device: '', deviceSetting: 'auto', hotkey: 'ctrl_l', handsfreeHotkey: 'double_ctrl_l', shortcuts: {hold:['ctrl_l'],toggle:['double_ctrl_l'],enter:[]}, shortcutCapture:false, postroll: 0.4, cleanup: false, cleanupStatus: null, cleanupError: '', tone: 'semi-formal', structure: 'lists', context: 'general', cleanupAvailable: true, vocabulary: [], corrections: {}, spelling: {}, devices: [], selected: null, preview: '', previewState: 'idle', previewError: '', timing: null, error: '' };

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
  status.setupPreparing = setupPreparing;
  resizeOverlay();
  for (const win of [overlay, settings, setup]) {
    if (win && !win.isDestroyed()) win.webContents.send('yapper:status', status);
  }
  sendOsdMenuData();
  updateTray();
}

function playSound(name) {
  if (sounds && overlay && !overlay.isDestroyed()) {
    overlay.webContents.send('yapper:sound', name);
  }
}

function handleEvent(event) {
  if (event.type === 'meter') {
    if (showBar && status.state === 'listening' && overlay && !overlay.isDestroyed()) {
      overlay.webContents.send('yapper:meter', event.levels);
    }
    return;
  }
  switch (event.type) {
    case 'download_progress': status.download = event.state === 'complete' ? null : event; break;
    case 'benchmark_progress': status.benchmarkProgress = event.message; break;
    case 'ready':
      status = { ...status, ready: event.ok, model: event.model, language: ['tiny', 'base'].includes(event.model) ? 'hinglish' : 'english', modelPath: event.model_path || null, device: event.device || '', deviceSetting: event.device_setting || 'auto', hotkey: event.hotkey, handsfreeHotkey: event.handsfree_hotkey || 'none', shortcuts: event.shortcuts, shortcutCapture:false, postroll: event.postroll, cleanup: event.cleanup, cleanupAvailable: event.cleanup_available, tone: event.tone, structure: event.structure, context: event.context, vocabulary: event.vocabulary, corrections: event.corrections, spelling: event.spelling || {}, state: event.ok ? 'idle' : 'error', error: event.error || '' };
      status.cleanupDevice = event.cleanup_device || 'cpu';
      status.developerMode = event.developer_mode;
      status.developerWorkspace = event.developer_workspace;
      status.developerTerms = event.developer_terms;
      status.voiceSend = event.voice_send_enabled;
      status.benchmarkProgress = '';
      status.cleanupStatus = null;
      status.cleanupBackend = '';
      if (event.ok) send({ command: 'microphones' });
      break;
    case 'state':
      if (status.state !== event.state) {
        if (event.state === 'listening') playSound('start');
      }
      status.state = event.state;
      if (event.state === 'error') status.error = event.error || 'Speech engine error';
      break;
    case 'microphones':
      status.devices = event.devices; status.selected = event.selected;
      if (pendingMicLabel) {
        const label = pendingMicLabel.toLowerCase();
        const matches = event.devices.filter(device => [device.name, device.label].some(value => {
          const name = (value || '').toLowerCase().trim();
          return name.length > 3 && label.includes(name);
        }));
        if (matches.length === 1) send({command: 'microphone', device: {name: matches[0].name, hostapi: matches[0].hostapi}});
        else status.error = 'Select your microphone in Settings to use the device you tested.';
        pendingMicLabel = '';
      }
      break;
    case 'microphone': status.selected = event.selected; status.error = ''; break;
    case 'cleanup': status.cleanup = event.enabled; status.error = ''; break;
    case 'cleanup_status': status.cleanupStatus = event.ok; status.cleanupError = event.error || ''; status.cleanupBackend = event.backend || ''; break;
    case 'cleanup_device_changing': restartPending = true; status.cleanupDevice = event.mode; status.ready = false; status.state = 'loading'; status.cleanupStatus = null; status.cleanupBackend = ''; status.error = ''; break;
    case 'tone': status.tone = event.tone; status.structure = event.structure; status.context = event.context; status.preview = ''; status.previewState = 'idle'; status.previewError = ''; status.error = ''; break;
    case 'device_setting': status.deviceSetting = event.mode; status.error = ''; break;
    case 'postroll': status.postroll = event.seconds; status.error = ''; break;
    case 'device_changing': restartPending = true; status.deviceSetting = event.mode; status.ready = false; status.state = 'loading'; status.device = ''; status.timing = null; status.error = ''; break;
    case 'model_changing': restartPending = true; status.model = event.model; status.language = ['tiny','base'].includes(event.model) ? 'hinglish' : 'english'; status.modelPath = event.model_path; status.ready = false; status.state = 'loading'; status.device = ''; status.timing = null; status.error = ''; break;
    case 'language_changing': restartPending = true; status.language = event.language; status.model = event.model; status.modelPath = null; status.ready = false; status.state = 'loading'; status.error = ''; break;
    case 'language': status.language = event.language; status.error = ''; break;
    case 'model': status.model = event.model; status.language = ['tiny','base'].includes(event.model) ? 'hinglish' : 'english'; status.modelPath = event.model_path; status.error = ''; break;
    case 'cleanup_preview':
      if (event.tone === status.tone && event.structure === status.structure && event.context === status.context) {
        status.preview = event.text; status.previewState = 'done'; status.previewError = ''; status.error = '';
      }
      break;
    case 'timing': status.timing = event; break;
    case 'transcript':
      lastTranscript = { text: event.text, pasted: !!event.pasted, reason: event.reason || '' };
      if (keepHistory) {
        try {
          history.add(event.text, event.seconds);
          settings?.webContents.send('library-changed');
        } catch { status.error = 'Could not save dictation history.'; }
      }
      if (event.pasted) {
        playSound('end');
        clearTimeout(cardTimer);
        if (transcriptCard && !transcriptCard.isDestroyed()) transcriptCard.hide();
      } else {
        // Keep the complete dictation available when focus changed or paste failed.
        clipboard.writeText(event.text);
        showTranscriptCard();
      }
      break;
    case 'vocabulary': status.vocabulary = event.terms; status.error = ''; break;
    case 'spelling': status.spelling = event.rules; status.error = ''; break;
    case 'developer': status.developerMode = event.enabled; status.developerWorkspace = event.workspace; status.developerTerms = event.terms; status.error = ''; break;
    case 'voice_send': status.voiceSend = event.enabled; status.error = ''; break;
    case 'local_api': status.localApi = {enabled:event.enabled,running:event.running,url:event.url,token:event.token,error:event.error}; break;
    case 'corrections': status.corrections = event.rules; status.error = ''; break;
    case 'shortcuts': status.shortcuts = event.bindings; status.hotkey = event.key; status.error = ''; break;
    case 'shortcut_capture': status.shortcutCapture = event.active; status.error = ''; break;
    case 'handsfree_hotkey': status.handsfreeHotkey = event.key; status.error = ''; break;
    case 'hotkey': status.hotkey = event.key; status.error = ''; break;
    case 'command_error':
      status.error = event.message;
      if (event.command === 'cleanup_preview') { status.previewState = 'error'; status.previewError = event.message; }
      break;
  }
  broadcast();
  if (setupPreparing && status.ready && (!status.cleanup || status.cleanupStatus === true)) {
    setupPreparing = false;
    status.setupPreparing = false;
    tutorialPending = true;
    saveUi();
    if (setup && !setup.isDestroyed()) setup.close();
    createOverlay();
    openSettings('home');
  }
}

function startBridge() {
  status.download = null;
  const venvPython = process.platform === 'win32'
    ? path.join(root, '.venv', 'Scripts', 'python.exe')
    : path.join(root, '.venv', 'bin', 'python');
  const bundledPython = path.join(root, 'python', process.platform === 'win32' ? 'python.exe' : 'bin/python3');
  const python = process.env.YAPPER_PYTHON || (fs.existsSync(venvPython) ? venvPython : (fs.existsSync(bundledPython) ? bundledPython : 'python'));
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
    status.download = null;
    if (restartPending && !quitting) {
      restartPending = false;
      startBridge();
      return;
    }
    if (!quitting) {
      status = { ...status, ready: false, state: 'error', error: code === 73 ? 'Another Yapper instance is running. Quit it from the tray, then restart this instance.' : `Speech engine stopped (${code}). Restart Yapper.` };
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
  if (dock === 'left') return [area.x + 2, Math.round(area.y + (area.height - height) / 2)];
  if (dock === 'right') return [area.x + area.width - width - 2, Math.round(area.y + (area.height - height) / 2)];
  return [Math.round(area.x + (area.width - width) / 2), area.y + area.height - height - 2];
}

function positionOverlay() {
  if (!overlay || overlay.isDestroyed()) return;
  clearTimeout(savePositionTimer);
  const display = screen.getAllDisplays().find(item => item.id === barDisplayId) || screen.getDisplayNearestPoint(screen.getCursorScreenPoint());
  barDisplayId = display.id;
  const [width, height] = overlay.getSize();
  const [x, y] = dockPosition(display.workArea, barDock, width, height);
  placingOverlay = true;
  overlay.setPosition(x, y);
  placingOverlay = false;
}

function followCursorMonitor() {
  if (!overlay || overlay.isDestroyed() || overlayDrag || dockGuides.length) return;
  const display = screen.getDisplayNearestPoint(screen.getCursorScreenPoint());
  if (display.id === barDisplayId) return;
  closeOsdMenu();
  barDisplayId = display.id;
  positionOverlay();
  positionTranscriptCard();
}

function resizeOverlay() {
  if (!overlay || overlay.isDestroyed()) return;
  // A fixed native window lets CSS animate the visible pill without a window-size jump.
  const size = barDock === 'bottom' ? [72, 32] : [32, 72];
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
      ...display.workArea, frame: false, transparent: true, focusable: false,
      skipTaskbar: true, resizable: false, show: false, alwaysOnTop: true,
      webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, nodeIntegration: false },
    });
    guide.setIgnoreMouseEvents(true);
    guide.loadFile(path.join(__dirname, 'dock-guide.html')).then(() => {
      if (!guide.isDestroyed() && dockGuides.includes(guide)) {
        guide.showInactive();
        guide.webContents.send('dock-preview', 'show');
        if (dockPreview?.displayId === display.id) guide.webContents.send('dock-preview', dockPreview.dock);
        overlay.moveTop();
      }
    }).catch(error => console.error('Could not show dock targets:', error));
    dockGuides.push(guide);
  }
  overlay.moveTop();
}

function hideDockGuides() {
  dockPreview = null;
  for (const guide of dockGuides) if (!guide.isDestroyed()) {
    guide.webContents.send('dock-preview', 'hide');
    setTimeout(() => { if (!guide.isDestroyed()) guide.destroy(); }, 240);
  }
  dockGuides = [];
}

function visibleBar() { return tutorialHighlight || (showBar && Date.now() >= hideUntil); }
function refreshBarVisibility() {
  clearTimeout(hideTimer);
  if (overlay && !overlay.isDestroyed()) {
    if (visibleBar()) overlay.showInactive(); else overlay.hide();
  }
  if (showBar && hideUntil > Date.now()) {
    hideTimer = setTimeout(() => { hideUntil = 0; saveUi(); refreshBarVisibility(); updateTray(); }, hideUntil - Date.now());
  }
}
function osdMenuData() { return {devices:status.devices,selected:status.selected,hasTranscript:!!lastTranscript?.text,
  lastText:lastTranscript?.text || '',language:status.language,model:status.model,state:status.state}; }
function sendOsdMenuData() {
  for (const win of [osdMenu,osdMicMenu,osdLanguageMenu]) if (win && !win.isDestroyed() && !win.webContents.isLoading())
    win.webContents.send('yapper:osd-menu-data',osdMenuData());
}
function closeMicMenu() {
  const win=osdMicMenu; osdMicMenu=null;
  if (win && !win.isDestroyed()) win.close();
  if (osdMenu && !osdMenu.isDestroyed()) osdMenu.webContents.send('yapper:osd-mic-state',false);
}
function closeLanguageMenu() {
  const win=osdLanguageMenu; osdLanguageMenu=null;
  if (win && !win.isDestroyed()) win.close();
  if (osdMenu && !osdMenu.isDestroyed()) osdMenu.webContents.send('yapper:osd-language-state',false);
}
function closeOsdMenu() {
  clearTimeout(menuTimer); clearTimeout(menuLeaveTimer);
  closeMicMenu();
  closeLanguageMenu();
  const win=osdMenu; osdMenu=null;
  if (win && !win.isDestroyed()) win.close();
}
function closeOsdMenuWhenUnfocused() {
  setTimeout(() => {
    const focused = BrowserWindow.getFocusedWindow();
    if (!focused || (focused !== osdMenu && focused !== osdMicMenu && focused !== osdLanguageMenu)) closeOsdMenu();
  }, 80);
}
function positionOsdMenu() {
  if (!osdMenu || osdMenu.isDestroyed() || !overlay || overlay.isDestroyed()) return;
  const bar=overlay.getBounds(), area=screen.getDisplayMatching(bar).workArea;
  const [width,height]=osdMenu.getSize();
  const desiredX=barDock==='left' ? bar.x+bar.width+8 : barDock==='right' ? bar.x-width-8 : bar.x+(bar.width-width)/2;
  const desiredY=barDock==='bottom' ? bar.y-height-8 : bar.y+(bar.height-height)/2;
  osdMenu.setPosition(Math.round(Math.max(area.x+8,Math.min(desiredX,area.x+area.width-width-8))),
    Math.round(Math.max(area.y+8,Math.min(desiredY,area.y+area.height-height-8))));
}
function positionSubMenu(win, rowOffset) {
  if (!win || win.isDestroyed() || !osdMenu || osdMenu.isDestroyed()) return;
  const parent=osdMenu.getBounds(), area=screen.getDisplayMatching(parent).workArea;
  const [width,height]=win.getSize();
  const right=parent.x+parent.width+4;
  const x=right+width<=area.x+area.width-8 ? right : parent.x-width-4;
  win.setPosition(Math.round(Math.max(area.x+8,Math.min(x,area.x+area.width-width-8))),
    Math.round(Math.max(area.y+8,Math.min(parent.y+rowOffset,area.y+area.height-height-8))));
}
function positionMicMenu() { positionSubMenu(osdMicMenu,98); }
function positionLanguageMenu() { positionSubMenu(osdLanguageMenu,136); }
function showMicMenu() {
  if (osdMicMenu && !osdMicMenu.isDestroyed()) return;
  if (!osdMenu || osdMenu.isDestroyed()) return;
  closeLanguageMenu();
  const area=screen.getDisplayMatching(osdMenu.getBounds()).workArea;
  const height=Math.min(area.height-16,Math.max(52,20+32*(status.devices.length+1)));
  const win=new BrowserWindow({width:216,height,frame:false,transparent:true,resizable:false,
    focusable:true,skipTaskbar:true,alwaysOnTop:true,hasShadow:false,show:false,
    webPreferences:{preload:path.join(__dirname,'preload.js'),contextIsolation:true,nodeIntegration:false}});
  osdMicMenu=win;
  win.loadFile(path.join(__dirname,'osd-microphones.html'));
  win.webContents.on('did-finish-load',()=>{
    if (osdMicMenu!==win) return;
    win.webContents.send('yapper:osd-menu-data',osdMenuData());
    positionMicMenu(); win.show();
    osdMenu?.webContents.send('yapper:osd-mic-state',true);
  });
  win.on('closed',()=>{if(osdMicMenu===win){osdMicMenu=null;osdMenu?.webContents.send('yapper:osd-mic-state',false);}});
  win.on('blur',closeOsdMenuWhenUnfocused);
  positionMicMenu();
  send({command:'microphones'});
}
function showLanguageMenu() {
  if (osdLanguageMenu && !osdLanguageMenu.isDestroyed()) return;
  if (!osdMenu || osdMenu.isDestroyed()) return;
  closeMicMenu();
  const win=new BrowserWindow({width:230,height:108,frame:false,transparent:true,resizable:false,
    focusable:true,skipTaskbar:true,alwaysOnTop:true,hasShadow:false,show:false,
    webPreferences:{preload:path.join(__dirname,'preload.js'),contextIsolation:true,nodeIntegration:false}});
  osdLanguageMenu=win;
  win.loadFile(path.join(__dirname,'osd-languages.html'));
  win.webContents.on('did-finish-load',()=>{
    if (osdLanguageMenu!==win) return;
    win.webContents.send('yapper:osd-menu-data',osdMenuData());
    positionLanguageMenu(); win.show();
    osdMenu?.webContents.send('yapper:osd-language-state',true);
  });
  win.on('closed',()=>{if(osdLanguageMenu===win){osdLanguageMenu=null;osdMenu?.webContents.send('yapper:osd-language-state',false);}});
  win.on('blur',closeOsdMenuWhenUnfocused);
  positionLanguageMenu();
}
function showOsdMenu() {
  if (Date.now()-lastMenuRequest<250) return;
  lastMenuRequest=Date.now();
  if (osdMenu && !osdMenu.isDestroyed()) { closeOsdMenu(); return; }
  if (!visibleBar()) return;
  const win=new BrowserWindow({width:242,height:296,frame:false,transparent:true,resizable:false,
    focusable:true,skipTaskbar:true,alwaysOnTop:true,hasShadow:false,show:false,
    webPreferences:{preload:path.join(__dirname,'preload.js'),contextIsolation:true,nodeIntegration:false}});
  osdMenu=win;
  win.loadFile(path.join(__dirname,'osd-menu.html'));
  win.webContents.on('did-finish-load',()=>{
    if (osdMenu!==win) return;
    win.webContents.send('yapper:osd-menu-data',osdMenuData());
    positionOsdMenu(); win.show();
    if (tutorialHighlight && settings && !settings.isDestroyed()) settings.webContents.send('tutorial:bar-opened');
  });
  win.on('closed',()=>{if(osdMenu===win){osdMenu=null;closeMicMenu();closeLanguageMenu();clearTimeout(menuTimer);}});
  win.on('blur',closeOsdMenuWhenUnfocused);
  positionOsdMenu();
  menuTimer=setTimeout(closeOsdMenu,15000);
  send({command:'microphones'});
}
function nearestDock(bounds) {
  const center = {x:bounds.x+bounds.width/2,y:bounds.y+bounds.height/2};
  return screen.getAllDisplays().flatMap(display => ['bottom','left','right'].map(dock => {
    const [x,y] = dockPosition(display.workArea,dock,bounds.width,bounds.height);
    return {display,dock,distance:(center.x-x-bounds.width/2)**2+(center.y-y-bounds.height/2)**2};
  })).sort((a,b) => a.distance-b.distance)[0];
}
function updateDockPreview(display, dock) {
  if (dockPreview?.displayId === display.id && dockPreview.dock === dock) return;
  dockPreview = {displayId:display.id,dock};
  for (const guide of dockGuides) if (!guide.isDestroyed() && !guide.webContents.isLoading()) {
    const guideDisplay = screen.getDisplayMatching(guide.getBounds());
    guide.webContents.send('dock-preview',guideDisplay.id === display.id ? dock : null);
  }
}
function uiPath() { return path.join(app.getPath('userData'), 'ui.json'); }
let profileName = null;
function titleCaseName(value) {
  return value.trim().toLowerCase().replace(/(^|[\s-])\p{L}/gu, match => match.toUpperCase());
}

function saveUi() {
  try { fs.writeFileSync(uiPath(), JSON.stringify({ showBar, barDock, barDisplayId, keepHistory, sounds, hideUntil, profileName, setupPreparing })); }
  catch (error) { console.error('Could not save bar position:', error); }
}

function loadUi() {
  try {
    const saved = JSON.parse(fs.readFileSync(uiPath(), 'utf8'));
    setupPreparing = !firstRun && saved.setupPreparing === true;
    if (typeof saved.profileName === 'string') profileName = titleCaseName(saved.profileName);
    showBar = saved.showBar !== false;
    keepHistory = saved.keepHistory !== false;
    sounds = saved.sounds !== false;
    hideUntil = Number(saved.hideUntil) || 0;
    if (['bottom', 'left', 'right'].includes(saved.barDock)) barDock = saved.barDock;
    if (Number.isInteger(saved.barDisplayId)) barDisplayId = saved.barDisplayId;
  } catch { /* defaults on first run */ }
}

function createOverlay() {
  overlay = new BrowserWindow({
    width: 72, height: 32, frame: false, transparent: true, resizable: false,
    focusable: false, skipTaskbar: true, alwaysOnTop: true, hasShadow: false,
    show: false, webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, nodeIntegration: false, autoplayPolicy: 'no-user-gesture-required', backgroundThrottling: false },
  });
  overlay.loadFile(path.join(__dirname, 'overlay.html'));
  overlay.webContents.on('did-finish-load', broadcast);
  overlay.webContents.on('context-menu', event => { event.preventDefault(); showOsdMenu(); });
  overlay.on('system-context-menu', event => { event.preventDefault(); showOsdMenu(); });
  overlay.on('will-move', (_event, newBounds) => {
    if (placingOverlay) return;
    showDockGuides();
    const closest = nearestDock(newBounds);
    updateDockPreview(closest.display, closest.dock);
  });
  overlay.on('moved', () => {
    if (placingOverlay) return;
    const bounds = overlay.getBounds();
    if (overlayDrag) {
      clearTimeout(savePositionTimer);
      const closest = nearestDock(bounds);
      updateDockPreview(closest.display, closest.dock);
      return;
    }
    const currentDisplay = screen.getAllDisplays().find(item => item.id === barDisplayId) || screen.getPrimaryDisplay();
    const [homeX, homeY] = dockPosition(currentDisplay.workArea, barDock, bounds.width, bounds.height);
    if (Math.abs(bounds.x - homeX) <= 1 && Math.abs(bounds.y - homeY) <= 1) {
      clearTimeout(savePositionTimer);
      hideDockGuides();
      return;
    }
    clearTimeout(savePositionTimer);
    const closest = nearestDock(bounds);
    updateDockPreview(closest.display, closest.dock);
    savePositionTimer = setTimeout(() => {
      barDock = closest.dock;
      barDisplayId = closest.display.id;
      broadcast();
      positionOverlay();
      saveUi();
      hideDockGuides();
    }, 180);
  });
  barDisplayId = screen.getDisplayNearestPoint(screen.getCursorScreenPoint()).id;
  positionOverlay();
  refreshBarVisibility();
}

function positionTranscriptCard() {
  if (!transcriptCard || transcriptCard.isDestroyed()) return;
  const display = overlay && !overlay.isDestroyed()
    ? screen.getDisplayMatching(overlay.getBounds()) : screen.getPrimaryDisplay();
  const area = display.workArea;
  const [width, height] = transcriptCard.getSize();
  const bar = overlay && !overlay.isDestroyed() ? overlay.getBounds() : null;
  const center = bar ? bar.x + bar.width / 2 : area.x + area.width / 2;
  let x = Math.max(area.x + 8, Math.min(Math.round(center - width / 2), area.x + area.width - width - 8));
  const above = bar && bar.y - height - 12 >= area.y + 8;
  let y = above ? bar.y - height - 12 : area.y + area.height - height - 16;
  if (bar && (barDock === 'left' || barDock === 'right')) {
    x = barDock === 'left' ? bar.x + bar.width + 12 : bar.x - width - 12;
    x = Math.max(area.x + 8, Math.min(x, area.x + area.width - width - 8));
    y = Math.max(area.y + 8, Math.min(Math.round(bar.y + bar.height / 2 - height / 2), area.y + area.height - height - 8));
  }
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
      transcriptCard.webContents.send('yapper:transcript', {...lastTranscript, dock: barDock});
    });
    transcriptCard.on('closed', () => { transcriptCard = null; });
  } else {
    transcriptCard.webContents.send('yapper:transcript', {...lastTranscript, dock: barDock});
  }
  positionTranscriptCard();
  transcriptCard.showInactive();
  playSound('popup');
}

function openSettings(page = 'general') {
  if (firstRun || setupPreparing) { openSetup(); return; }
  if (typeof page !== 'string') page = 'general';
  if (settings && !settings.isDestroyed()) {
    if (settings.isMinimized()) settings.restore();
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
  settings.on('closed', () => {
    if (status.shortcutCapture) send({command:'shortcut_capture',active:false});
    if (tutorialHighlight) {
      tutorialHighlight = false;
      if (overlay && !overlay.isDestroyed()) overlay.webContents.send('tutorial:highlight', false);
      refreshBarVisibility();
    }
    settings = null;
  });
}

function openSetup() {
  if (setup && !setup.isDestroyed()) { setup.show(); setup.focus(); return; }
  setup = new BrowserWindow({
    width: 860, height: 590, minWidth: 760, minHeight: 510,
    title: 'Set up Yapper', icon: appIcon, backgroundColor: '#0b0b0b', autoHideMenuBar: true,
    webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, nodeIntegration: false },
  });
  setup.loadFile(path.join(__dirname, 'setup.html'), {hash: setupPreparing ? 'preparing' : ''});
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
    { label: 'Show Flow Bar', type: 'checkbox', checked: visibleBar(), click: (item) => {
      showBar = item.checked; hideUntil = 0;
      if (!showBar) hideDockGuides();
      refreshBarVisibility();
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
  try {
    history = require('./history')(path.join(app.getPath('userData'), 'dictations.sqlite'));
    const savedText = history.latest();
    if (savedText) lastTranscript = { text: savedText, pasted: false, reason: '' };
  }
  catch (err) { console.error('History unavailable', err); }
  const icon = nativeImage.createFromPath(appIcon);
  if (icon.isEmpty()) throw new Error(`Could not load application icon: ${appIcon}`);
  tray = new Tray(icon);
  tray.on('click', () => openSettings('home'));
  if (!firstRun && !setupPreparing) createOverlay();
  if (firstRun || setupPreparing) openSetup();
  updateTray();
  if (!firstRun) startBridge();
  screen.on('display-metrics-changed', positionOverlay);
  screen.on('display-added', followCursorMonitor);
  screen.on('display-removed', followCursorMonitor);
  monitorFollowTimer = setInterval(followCursorMonitor, 150);
});

app.on('window-all-closed', () => {});

ipcMain.handle('yapper:snapshot', () => status);
ipcMain.handle('tutorial:pending', (event) => {
  if (event.sender !== settings?.webContents) return false;
  if (!status.ready) return false;
  const pending = tutorialPending;
  tutorialPending = false;
  return pending;
});
ipcMain.on('tutorial:highlight-bar', (event, active) => {
  if (event.sender !== settings?.webContents) return;
  tutorialHighlight = active === true;
  refreshBarVisibility();
  if (overlay && !overlay.isDestroyed()) overlay.webContents.send('tutorial:highlight', tutorialHighlight);
});
ipcMain.handle('yapper:profile-name', (event, value) => {
  if (event.sender !== settings?.webContents) throw Error('Invalid window');
  if (typeof value === 'string') {
    profileName = titleCaseName(value.slice(0, 40));
    saveUi();
  }
  return profileName;
});
ipcMain.handle('setup:complete', (event, choice) => {
  if (!firstRun || event.sender !== setup?.webContents) throw Error('Setup is not active');
  if (!['english', 'hinglish'].includes(choice?.language)) throw Error('Choose English or Hinglish');
  if (typeof choice.displayName !== 'string' || !choice.displayName.trim() || choice.displayName.trim().length > 40) throw Error('Enter your name');
  if (!['ctrl_l', 'ctrl_r', 'alt_l', 'alt_r', 'f8', 'f9', 'pause', 'scroll_lock'].includes(choice?.hotkey)) throw Error('Choose a supported shortcut');
  const shortcuts = choice.shortcuts;
  const allowed = ['none','mouse_middle','mouse_x1','mouse_x2','f8','f9','f10'];
  if (!shortcuts || !Array.isArray(shortcuts.hold) || shortcuts.hold.length !== 1 || shortcuts.hold[0] !== choice.hotkey ||
      !['toggle','enter'].every(group => Array.isArray(shortcuts[group]) && shortcuts[group].length <= 1 && shortcuts[group].every(key => (allowed.includes(key) && key !== 'none') || (group === 'toggle' && key === 'double_ctrl_l'))) ||
      shortcuts.enter.includes('mouse_middle') || new Set([...shortcuts.hold,...shortcuts.toggle,...shortcuts.enter]).size !== shortcuts.hold.length + shortcuts.toggle.length + shortcuts.enter.length)
    throw Error('Choose different supported shortcuts for each action');
  const configFile = path.join(app.getPath('home'), '.yapper', 'config.json');
  fs.mkdirSync(path.dirname(configFile), { recursive: true });
  let existing = {};
  try { existing = JSON.parse(fs.readFileSync(configFile, 'utf8')); } catch { /* First installation */ }
  fs.writeFileSync(configFile, JSON.stringify({...existing, version: 2, model: choice.language === 'hinglish' ? 'tiny' : 'cohere-nano', precision: 'int8', hotkey: choice.hotkey, shortcuts, cleanup_enabled: true, benchmark_pending: true}, null, 2));
  pendingMicLabel = typeof choice.microphoneLabel === 'string' ? choice.microphoneLabel : '';
  profileName = titleCaseName(choice.displayName);
  firstRun = false;
  setupPreparing = true;
  saveUi();
  broadcast();
  startBridge();
});
ipcMain.handle('setup:retry', (event) => {
  if (!setupPreparing || event.sender !== setup?.webContents) throw Error('Setup is not active');
  if (status.state !== 'error' && !(status.ready && status.cleanupStatus === false)) return;
  status = {...status, ready: false, state: 'loading', error: '', cleanupError: '', cleanupStatus: null, download: null, benchmarkProgress: ''};
  broadcast();
  if (bridge && bridge.exitCode === null && !bridge.killed && send({command:'quit'})) {
    restartPending = true;
  } else {
    startBridge();
  }
});
ipcMain.handle('yapper:choose-workspace', async (event) => {
  if (event.sender !== settings?.webContents) throw Error('Invalid window');
  const selection = await dialog.showOpenDialog(settings, {title:'Choose developer workspace', properties:['openDirectory']});
  return selection.canceled ? null : selection.filePaths[0];
});
ipcMain.handle('yapper:choose-model', async (event, model) => {
  if (event.sender !== settings?.webContents) throw Error('Invalid window');
  if (!['local-whisper-gguf', 'local-whisper-ct2'].includes(model)) throw Error('Unsupported model type');
  const folder = model === 'local-whisper-ct2';
  const result = await dialog.showOpenDialog(settings, {
    title: folder ? 'Choose a CTranslate2 Whisper model folder' : 'Choose a speech GGUF model',
    properties: [folder ? 'openDirectory' : 'openFile'],
    ...(!folder ? { filters: [{ name: 'GGUF speech model', extensions: ['gguf'] }] } : {}),
  });
  return result.canceled ? null : result.filePaths[0];
});
const loginArgs = app.isPackaged ? ['--background'] : [__dirname, '--background'];
ipcMain.handle('library', async (event, action, value) => {
  if (event.sender !== settings?.webContents) throw Error('Invalid window');
  if (action === 'export-dictionary') {
    const selection = await dialog.showSaveDialog(settings, {title:'Export personal dictionary', defaultPath:'Yapper-dictionary.json', filters:[{name:'JSON',extensions:['json']}]});
    if (selection.canceled) return false;
    fs.writeFileSync(selection.filePath, JSON.stringify({version:1, vocabulary:status.vocabulary || [], spelling:status.spelling || {}}, null, 2), 'utf8');
    return true;
  } else if (action === 'edit') {
    if (!history) throw Error('History unavailable');
    history.edit(value.id, value.original, value.text);
    if (lastTranscript?.text === value.original && history.latest() === value.text.trim()) {
      lastTranscript = {...lastTranscript, text:value.text.trim()};
      updateTray();
      sendOsdMenuData();
    }
    return true;
  } else if (action === 'delete') {
    history.remove(value);
    const savedText = history.latest();
    lastTranscript = savedText ? { text: savedText, pasted: false, reason: '' } : null;
    transcriptCard?.hide();
    updateTray();
    sendOsdMenuData();
  } else if (action === 'bar') {
    showBar = !!value; hideUntil = 0;
    refreshBarVisibility();
    updateTray();
  } else if (action === 'save') keepHistory = !!value;
  else if (action === 'sounds') sounds = !!value;
  else if (action === 'login') app.setLoginItemSettings({openAtLogin: !!value, args: loginArgs});
  else if (action === 'copy') return clipboard.writeText(String(value));
  else if (action === 'read') return {
    ...(history?.read(value) ?? {rows:[],days:[],unavailable:true}), showBar:visibleBar(), keepHistory, sounds,
    login: process.platform === 'win32' && app.getLoginItemSettings({args: loginArgs}).openAtLogin
  };
  saveUi();
});
ipcMain.handle('history:backup', async (event, action) => {
  if (event.sender !== settings?.webContents || !history) throw Error('History unavailable');
  const filters = [{name:'Yapper SQLite database', extensions:['sqlite']}];
  if (action === 'export') {
    const result = await dialog.showSaveDialog(settings, {title:'Export Yapper backup',defaultPath:`Yapper-backup-${new Date().toISOString().slice(0,10)}.sqlite`,filters});
    if (result.canceled) return null;
    if (fs.existsSync(result.filePath)) throw Error('Choose a new backup filename.');
    const configFile = path.join(app.getPath('home'), '.yapper', 'config.json');
    const config = fs.existsSync(configFile) ? JSON.parse(fs.readFileSync(configFile, 'utf8')) : {};
    const ui = {showBar, barDock, barDisplayId, keepHistory, sounds, profileName,
      login: process.platform === 'win32' && app.getLoginItemSettings({args:loginArgs}).openAtLogin};
    history.exportDatabase(result.filePath, {config, ui});
    return 'History and settings exported';
  }
  if (action === 'import') {
    if (!['idle', 'done', 'copied', 'error'].includes(status.state)) throw Error('Finish dictation before importing a backup.');
    const result = await dialog.showOpenDialog(settings, {title:'Import Yapper backup',properties:['openFile'],filters});
    if (result.canceled) return null;
    const configFile = path.join(app.getPath('home'), '.yapper', 'config.json');
    const resultInfo = history.importDatabase(result.filePaths[0], backup => {
      if (!backup.config || typeof backup.config !== 'object' || Array.isArray(backup.config) || !backup.ui || typeof backup.ui !== 'object' || Array.isArray(backup.ui)) throw Error('Invalid backup settings');
      const config = {...backup.config, benchmark_pending:false};
      const ui = backup.ui;
      for (const key of ['showBar','keepHistory','sounds','login']) if (typeof ui[key] !== 'boolean') throw Error('Invalid backup settings');
      if (!['bottom','left','right'].includes(ui.barDock) || (ui.profileName !== null && typeof ui.profileName !== 'string') || (ui.barDisplayId !== null && !Number.isInteger(ui.barDisplayId))) throw Error('Invalid backup settings');
      const originalConfig = fs.existsSync(configFile) ? fs.readFileSync(configFile) : null;
      const originalUi = fs.existsSync(uiPath()) ? fs.readFileSync(uiPath()) : null;
      try {
        fs.mkdirSync(path.dirname(configFile), {recursive:true});
        fs.writeFileSync(configFile, JSON.stringify(config, null, 2));
        fs.writeFileSync(uiPath(), JSON.stringify({...ui, hideUntil:0}, null, 2));
        if (process.platform === 'win32') app.setLoginItemSettings({openAtLogin:ui.login, args:loginArgs});
      } catch (error) {
        if (originalConfig) fs.writeFileSync(configFile, originalConfig); else fs.rmSync(configFile, {force:true});
        if (originalUi) fs.writeFileSync(uiPath(), originalUi); else fs.rmSync(uiPath(), {force:true});
        throw error;
      }
      loadUi();
      refreshBarVisibility();
      positionOverlay();
    });
    const text = history.latest();
    lastTranscript = text ? {text,pasted:false,reason:''} : null;
    sendOsdMenuData();
    updateTray();
    if (resultInfo.settings) {
      settings.webContents.send('yapper:settings-restored');
      restartPending = true;
      status.ready = false;
      status.state = 'loading';
      broadcast();
      if (!send({command:'quit'})) { restartPending = false; startBridge(); }
    }
    return `Imported ${resultInfo.count} dictations${resultInfo.settings ? ' and restored settings' : ' (history-only backup)'}`;
  }
  throw Error('Unknown backup action');
});
ipcMain.on('yapper:copy-transcript', () => {
  if (lastTranscript) clipboard.writeText(lastTranscript.text);
  if (transcriptCard && !transcriptCard.isDestroyed()) {
    transcriptCard.hide();
  }
});
ipcMain.on('yapper:dismiss-transcript', () => {
  clearTimeout(cardTimer);
  if (transcriptCard && !transcriptCard.isDestroyed()) transcriptCard.hide();
});
ipcMain.on('yapper:command', (_event, command) => {
  if (!command || !['microphones', 'microphone', 'cleanup', 'cleanup_device', 'tone', 'device', 'model', 'language', 'postroll', 'cleanup_preview', 'vocabulary', 'corrections', 'spelling', 'learn_spelling', 'hotkey', 'handsfree_hotkey', 'shortcuts', 'shortcut_capture', 'developer', 'voice_send', 'local_api'].includes(command.command)) return;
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

ipcMain.on('yapper:osd-menu-pointer',(event,state)=>{
  if (![osdMenu?.webContents,osdMicMenu?.webContents,osdLanguageMenu?.webContents].includes(event.sender)) return;
  clearTimeout(menuLeaveTimer);
  if (state==='leave') menuLeaveTimer=setTimeout(closeOsdMenu,650);
  clearTimeout(menuTimer); menuTimer=setTimeout(closeOsdMenu,15000);
});
ipcMain.on('yapper:osd-drag', (event, phase) => {
  if (event.sender !== overlay?.webContents || !overlay || overlay.isDestroyed()) return;
  if (phase === 'start') {
    overlayDrag = { cursor: screen.getCursorScreenPoint(), bounds: overlay.getBounds(), moved: false };
    return;
  }
  if (!overlayDrag) return;
  if (phase === 'move') {
    const cursor = screen.getCursorScreenPoint();
    const x = Math.round(overlayDrag.bounds.x + cursor.x - overlayDrag.cursor.x);
    const y = Math.round(overlayDrag.bounds.y + cursor.y - overlayDrag.cursor.y);
    if (Math.abs(x - overlayDrag.bounds.x) + Math.abs(y - overlayDrag.bounds.y) < 3) return;
    overlayDrag.moved = true;
    showDockGuides();
    overlay.setPosition(x, y);
    const closest = nearestDock(overlay.getBounds());
    updateDockPreview(closest.display, closest.dock);
    return;
  }
  if (phase === 'end') {
    const moved = overlayDrag.moved;
    overlayDrag = null;
    if (!moved) return;
    clearTimeout(savePositionTimer);
    const closest = nearestDock(overlay.getBounds());
    barDock = closest.dock;
    barDisplayId = closest.display.id;
    broadcast();
    positionOverlay();
    saveUi();
    hideDockGuides();
  }
});
ipcMain.on('yapper:osd-menu-action',(event,action,value)=>{
  if (![osdMenu?.webContents,osdMicMenu?.webContents,osdLanguageMenu?.webContents].includes(event.sender)) return;
  if (action==='microphone-open' && event.sender===osdMenu?.webContents) {showMicMenu();return;}
  if (action==='microphone-close') {closeMicMenu();return;}
  if (action==='language-open' && event.sender===osdMenu?.webContents) {showLanguageMenu();return;}
  if (action==='language-close') {closeLanguageMenu();return;}
  closeOsdMenu();
  if (action==='hide') {
    hideUntil=Date.now()+60*60*1000;
    refreshBarVisibility();saveUi();updateTray();
  } else if (action==='settings') openSettings('general');
  else if (action==='history') openSettings('home');
  else if (action==='microphone-select') {
    if (value===null || (value && typeof value.name==='string' && typeof value.hostapi==='string' &&
      status.devices.some(device=>device.name===value.name && device.hostapi===value.hostapi)))
      send({command:'microphone',device:value});
  } else if (action==='language-select' && ['english','hinglish'].includes(value)) {
    if (!send({command:'language',language:value})) {
      status.error='The speech engine is not running.';
      broadcast();
    }
  } else if (action==='paste' && lastTranscript?.text) {
    clipboard.writeText(lastTranscript.text);
    setTimeout(()=>send({command:'paste_last'}),90);
  }
});

app.on('before-quit', () => {
  quitting = true;
  clearInterval(monitorFollowTimer);
  hideDockGuides();
  closeOsdMenu();
  history?.close();
  send({ command: 'quit' });
  setTimeout(() => { if (bridge && !bridge.killed) bridge.kill(); }, 1500).unref();
});
