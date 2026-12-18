const {app,BrowserWindow,ipcMain}=require('electron');
const path=require('node:path');
const fs=require('node:fs');
const dir=fs.mkdtempSync(path.join(app.getPath('temp'),'yapper-test-'));
app.setPath('userData',dir);
app.whenReady().then(async()=>{
  const file=path.join(dir,'test.sqlite');
  let db=require('./history')(file);
  db.add('Hello <b>world</b>',2);
  db.close();
  db=require('./history')(file);
  ipcMain.handle('library',(_,action,value)=>db.read(value));
  const status={ready:true,hotkey:'ctrl_l',devices:[],state:'idle',shortcuts:{hold:['ctrl_l'],toggle:[],enter:[]},shortcutCapture:false};
  ipcMain.handle('yapper:snapshot',()=>status);
  ipcMain.on('yapper:command',(event,command)=>{
    if(command.command==='shortcut_capture') status.shortcutCapture=command.active;
    else if(command.command==='shortcuts') status.shortcuts=command.bindings;
    event.sender.send('yapper:status',status);
  });
  const win=new BrowserWindow({show:false,width:1180,height:810,webPreferences:{preload:path.join(__dirname,'preload.js')}});
  win.webContents.on('console-message',(_,details)=>console.log(details.message));
  await win.loadFile(path.join(__dirname,'settings.html'),{hash:'home'});
  win.setSize(820,590);
  await new Promise(resolve=>setTimeout(resolve,100));
  await win.webContents.executeJavaScript('refresh()');
  const compact=await win.webContents.executeJavaScript(`(()=>({
    overflow:document.documentElement.scrollWidth>innerWidth,
    historyVisible:document.querySelector('article')?.getBoundingClientRect().bottom<=innerHeight,
    dateLabel:document.getElementById('dateButton').getAttribute('aria-label')
  }))()`);
  if(compact.overflow||!compact.historyVisible||compact.dateLabel!=='Filter dictations by date')
    throw Error('Compact dashboard layout failed: '+JSON.stringify(compact));
  for (const page of ['general','system','privacy','dictionary','writing']) {
    const layout=await win.webContents.executeJavaScript(`(()=>{
      navigate('${page}');
      const section=document.getElementById('${page}');
      return {visible:!section.hidden,overflow:document.documentElement.scrollWidth>innerWidth};
    })()`);
    if (!layout.visible||layout.overflow) throw Error(`${page} compact layout failed: ${JSON.stringify(layout)}`);
  }
  win.setSize(1180,810);
  const shortcutResult=await win.webContents.executeJavaScript(`(async()=>{
    const wait=()=>new Promise(resolve=>setTimeout(resolve,100));
    navigate('general'); document.getElementById('open-shortcuts').click();
    const label=document.querySelector('.shortcut-key-label').textContent;
    document.querySelectorAll('.shortcut-row')[1].querySelector('button').click(); await wait();
    const ready=current.shortcutCapture;
    document.getElementById('capture-target').dispatchEvent(new PointerEvent('pointerdown',{button:1,bubbles:true,cancelable:true}));
    const captured=document.getElementById('capture-target').textContent;
    document.getElementById('capture-save').click(); await wait();
    const saved=current.shortcuts.toggle[0];
    document.querySelectorAll('.shortcut-row')[2].querySelector('button').click(); await wait();
    const target=document.getElementById('capture-target');
    target.dispatchEvent(new KeyboardEvent('keydown',{code:'ControlLeft',bubbles:true}));
    target.dispatchEvent(new KeyboardEvent('keydown',{code:'F9',bubbles:true}));
    target.dispatchEvent(new KeyboardEvent('keyup',{code:'F9',bubbles:true}));
    target.dispatchEvent(new KeyboardEvent('keyup',{code:'ControlLeft',bubbles:true}));
    document.getElementById('capture-save').click(); await wait();
    const enter=current.shortcuts.enter[0];
    document.querySelectorAll('.shortcut-row')[1].querySelector('.shortcut-bindings > button').click(); await wait();
    document.querySelector('[data-mouse-binding=mouse_x1]').click();
    document.getElementById('capture-save').click(); await wait();
    const mouseChoice=current.shortcuts.toggle[1];
    document.getElementById('shortcut-done').click();
    return {label,ready,captured,saved,enter,mouseChoice};
  })()`);
  console.log(shortcutResult);
  if(shortcutResult.label!=='Left Ctrl'||!shortcutResult.ready||shortcutResult.captured!=='Middle Click'||shortcutResult.saved!=='mouse_middle'||shortcutResult.enter!=='ctrl_l+f9'||shortcutResult.mouseChoice!=='mouse_x1')throw Error('Shortcut capture failed: '+JSON.stringify(shortcutResult));
  const result=await win.webContents.executeJavaScript(`(async()=>{
    await refresh();
    const text=document.querySelector('article p').textContent;
    document.querySelector('[data-page=insights]').click();
    const speed=document.querySelector('#stats .metric:last-child div').textContent;
    const cells=document.querySelectorAll('#heat i').length;
    document.querySelector('#settingsNav').click();
    document.querySelector('[data-page=system]').click();
    return {text,speed,cells,system:!!document.querySelector('#system').offsetWidth,language:!!document.querySelector('#language')};
  })()`);
  console.log(result);
  const copyStyle=await win.webContents.executeJavaScript(`(()=>{
    document.querySelector('#system details').open=true;
    return getComputedStyle(document.querySelector('#system details p strong')).display;
  })()`);
  if(copyStyle!=='inline')throw Error('Advanced model help copy lost inline emphasis');
  db.remove('all');
  if(result.text!=='Hello <b>world</b>'||result.speed!=='60'||result.cells!==112||!result.system||!result.language||db.read().rows.length)throw Error('Dashboard test failed');
  const setup=new BrowserWindow({show:false,width:860,height:590,webPreferences:{preload:path.join(__dirname,'preload.js')}});
  await setup.loadFile(path.join(__dirname,'setup.html'));
  const wizard=await setup.webContents.executeJavaScript(`(()=>{
    show(2);
    document.dispatchEvent(new KeyboardEvent('keydown',{code:'ControlLeft',ctrlKey:true,bubbles:true}));
    const shortcut=$('shortcut').value, tested=!$('key-next').disabled;
    $('key-next').click();
    $('setup-toggle').value='mouse_middle'; $('setup-enter').value='f9';
    $('shortcut-options-next').click();
    document.querySelector('[data-language=hinglish]').click();
    return {shortcut,tested,language:selectedLanguage,step,toggle:$('setup-toggle').value,enter:$('setup-enter').value};
  })()`);
  if(wizard.shortcut!=='ctrl_l'||!wizard.tested||wizard.language!=='hinglish'||wizard.step!==4||wizard.toggle!=='mouse_middle'||wizard.enter!=='f9')throw Error('Setup wizard test failed');
  db.close();
  fs.unlinkSync(file);
  app.quit();
}).catch(err=>{console.error(err);app.exit(1)});
