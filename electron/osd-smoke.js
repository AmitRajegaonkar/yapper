const {app,BrowserWindow,ipcMain}=require('electron');
const path=require('node:path');
const fs=require('node:fs');
const data=path.join(app.getPath('temp'),'yapper-osd-smoke');
fs.mkdirSync(data,{recursive:true}); app.setPath('userData',data);
ipcMain.handle('yapper:snapshot',()=>({ready:true,state:'idle',dock:'bottom'}));
const actions=[];
const dragPhases=[];
ipcMain.on('yapper:osd-menu-action',(_event,action,value)=>actions.push({action,value}));
ipcMain.on('yapper:osd-drag',(_event,phase)=>dragPhases.push(phase));
ipcMain.on('yapper:osd-menu-resize',()=>{});
const preload=path.join(__dirname,'preload.js');
async function page(file,width,height){
  const win=new BrowserWindow({show:false,frame:false,transparent:true,width,height,webPreferences:{preload,contextIsolation:true,nodeIntegration:false}});
  await win.loadFile(path.join(__dirname,file)); return win;
}
app.whenReady().then(async()=>{
  const overlay=await page('overlay.html',72,32);
  await new Promise(resolve=>setTimeout(resolve,50));
  overlay.webContents.send('yapper:status',{ready:true,state:'idle',dock:'bottom'});
  const idle=await overlay.webContents.executeJavaScript("getComputedStyle(document.querySelector('.bar')).width");
  const bottomGap=await overlay.webContents.executeJavaScript("({gap:innerHeight-document.querySelector('.bar').getBoundingClientRect().bottom,height:innerHeight,body:document.body.getBoundingClientRect().height,pill:document.querySelector('.bar').getBoundingClientRect().toJSON()})");
  if(Math.abs(bottomGap.gap-2)>1)throw Error(`Bottom pill gap failed: ${JSON.stringify(bottomGap)}`);
  const bottomCenter={x:bottomGap.pill.x+bottomGap.pill.width/2,y:bottomGap.pill.y+bottomGap.pill.height/2};
  overlay.webContents.debugger.attach('1.3');
  await overlay.webContents.debugger.sendCommand('Input.dispatchMouseEvent',{type:'mouseMoved',x:0,y:0});
  await overlay.webContents.debugger.sendCommand('Input.dispatchMouseEvent',{type:'mouseMoved',...bottomCenter});
  await new Promise(resolve=>setTimeout(resolve,300));
  const hover=await overlay.webContents.executeJavaScript(`(()=>({
    width:getComputedStyle(document.querySelector('.bar')).width,
    iconOpacity:getComputedStyle(document.querySelector('.mic-icon')).opacity,
    hovered:document.querySelector('.bar').matches(':hover'),
    rect:document.querySelector('.bar').getBoundingClientRect().toJSON()
  }))()`);
  if(parseFloat(hover.width)<50||parseFloat(hover.iconOpacity)<.9)
    throw Error(`Pill hover failed: ${JSON.stringify(hover)}`);
  await overlay.webContents.debugger.sendCommand('Input.dispatchMouseEvent',{type:'mousePressed',...bottomCenter,button:'left',clickCount:1});
  await overlay.webContents.debugger.sendCommand('Input.dispatchMouseEvent',{type:'mouseMoved',x:bottomCenter.x+6,y:bottomCenter.y,button:'left',buttons:1});
  await overlay.webContents.debugger.sendCommand('Input.dispatchMouseEvent',{type:'mouseReleased',x:bottomCenter.x+6,y:bottomCenter.y,button:'left',clickCount:1});
  await new Promise(resolve=>setTimeout(resolve,60));
  if(!dragPhases.includes('start')||!dragPhases.includes('move')||!dragPhases.includes('end'))
    throw Error(`Pill drag events failed: ${dragPhases.join(',')}`);
  overlay.webContents.debugger.detach();
  overlay.webContents.send('yapper:status',{ready:true,state:'listening',dock:'bottom'});
  await new Promise(resolve=>setTimeout(resolve,500));
  const active=await overlay.webContents.executeJavaScript("(()=>{const bar=document.querySelector('.bar');bar.style.transition='none';return {width:getComputedStyle(bar).width,state:bar.className}})()");
  if(idle!=='38px'||parseFloat(active.width)<58)throw Error(`Pill transition failed: ${idle} -> ${JSON.stringify(active)}`);
  if(!await overlay.webContents.executeJavaScript("document.querySelector('.mic-icon').complete && document.querySelector('.mic-icon').naturalWidth > 0"))
    throw Error('Hover microphone icon failed to load');
  overlay.setSize(32,72);
  for(const dock of ['left','right']){
    overlay.webContents.send('yapper:status',{ready:true,state:'listening',dock});
    await new Promise(resolve=>setTimeout(resolve,60));
    overlay.webContents.send('yapper:meter',[1,1,1,1,1,1,1]);
    await new Promise(resolve=>setTimeout(resolve,100));
    const wave=await overlay.webContents.executeJavaScript(`(()=>{
      const pill=document.querySelector('.bar').getBoundingClientRect();
      const content=document.querySelector('.wave').getBoundingClientRect();
      return {pill:{x:pill.x,y:pill.y,w:pill.width,h:pill.height},content:{x:content.x,y:content.y,w:content.width,h:content.height}};
    })()`);
    if(wave.content.x<wave.pill.x||wave.content.y<wave.pill.y||
       wave.content.x+wave.content.w>wave.pill.x+wave.pill.w||
       wave.content.y+wave.content.h>wave.pill.y+wave.pill.h)
      throw Error(`${dock} waveform leaves pill: ${JSON.stringify(wave)}`);
    overlay.webContents.send('yapper:status',{ready:true,state:'idle',dock});
    for(let attempt=0;attempt<10;attempt++){
      if(await overlay.webContents.executeJavaScript("document.querySelector('.bar').classList.contains('idle')"))break;
      await new Promise(resolve=>setTimeout(resolve,30));
    }
    const edgeGap=await overlay.webContents.executeJavaScript(
      dock==='left' ? "document.querySelector('.bar').getBoundingClientRect().left" :
      "innerWidth-document.querySelector('.bar').getBoundingClientRect().right");
    if(Math.abs(edgeGap-2)>1)throw Error(`${dock} pill gap failed: ${edgeGap}`);
    const sideCenter=await overlay.webContents.executeJavaScript("(()=>{const r=document.querySelector('.bar').getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()");
    overlay.webContents.debugger.attach('1.3');
    await overlay.webContents.debugger.sendCommand('Input.dispatchMouseEvent',{type:'mouseMoved',x:0,y:0});
    await overlay.webContents.debugger.sendCommand('Input.dispatchMouseEvent',{type:'mouseMoved',...sideCenter});
    await new Promise(resolve=>setTimeout(resolve,250));
    const icon=await overlay.webContents.executeJavaScript(`(()=>{
      const pill=document.querySelector('.bar').getBoundingClientRect();
      const image=document.querySelector('.mic-icon'); image.style.transition='none';
      const content=image.getBoundingClientRect();
      return {pill:{x:pill.x,y:pill.y,w:pill.width,h:pill.height},content:{x:content.x,y:content.y,w:content.width,h:content.height},opacity:getComputedStyle(image).opacity,state:document.querySelector('.bar').className,hover:document.querySelector('.bar').matches(':hover')};
    })()`);
    overlay.webContents.debugger.detach();
    if(parseFloat(icon.opacity)<.9||icon.content.x<icon.pill.x||icon.content.y<icon.pill.y||
       icon.content.x+icon.content.w>icon.pill.x+icon.pill.w||
       icon.content.y+icon.content.h>icon.pill.y+icon.pill.h)
      throw Error(`${dock} hover icon leaves pill: ${JSON.stringify(icon)}`);
  }
  const guide=await page('dock-guide.html',300,300);
  guide.webContents.send('dock-preview','right');
  await new Promise(resolve=>setTimeout(resolve,30));
  if(!await guide.webContents.executeJavaScript("document.body.classList.contains('preview-right')"))throw Error('Dock preview failed');
  const menu=await page('osd-menu.html',242,296);
  menu.webContents.send('yapper:osd-menu-data',{devices:[{name:'Test Mic',hostapi:'WASAPI',label:'Test Mic'}],selected:null,hasTranscript:true,lastText:'Saved earlier transcript',language:'english',model:'cohere-nano'});
  await new Promise(resolve=>setTimeout(resolve,220));
  const state=await menu.webContents.executeJavaScript(`(()=>{
    const images=[...document.images];
    const noScroll=document.documentElement.scrollHeight<=document.documentElement.clientHeight;
    document.getElementById('microphone').dispatchEvent(new MouseEvent('mouseenter'));
    document.getElementById('language').dispatchEvent(new MouseEvent('mouseenter'));
    document.querySelector('[data-action=settings]').click();
    const mic=document.getElementById('microphone').getBoundingClientRect();
    const language=document.getElementById('language').getBoundingClientRect();
    const paste=document.getElementById('paste').getBoundingClientRect();
    return {noScroll,iconsLoaded:images.every(image=>image.complete&&image.naturalWidth>0),pasteEnabled:!document.getElementById('paste').disabled,preview:document.getElementById('last-preview').textContent,model:document.getElementById('language-model').textContent,rowsSpaced:mic.height>=35&&language.height>=46&&paste.height>=46&&language.top-mic.bottom>=3,rowHeights:[mic.height,language.height,paste.height],rowGap:language.top-mic.bottom};
  })()`);
  const mic=await page('osd-microphones.html',216,84);
  mic.webContents.send('yapper:osd-menu-data',{devices:[{name:'Test Mic',hostapi:'WASAPI',label:'Test Mic'}],selected:null,hasTranscript:true});
  await new Promise(resolve=>setTimeout(resolve,50));
  await mic.webContents.executeJavaScript("document.querySelectorAll('#choices button')[1].click()");
  const languages=await page('osd-languages.html',230,108);
  languages.webContents.send('yapper:osd-menu-data',{model:'cohere-nano',language:'english',state:'idle'});
  await new Promise(resolve=>setTimeout(resolve,50));
  const languageState=await languages.webContents.executeJavaScript(`(()=>{
    const selected=document.querySelector('[data-model=cohere-nano]').classList.contains('selected');
    document.querySelector('[data-model=tiny]').click();
    return {selected,noScroll:document.documentElement.scrollHeight<=document.documentElement.clientHeight};
  })()`);
  await new Promise(resolve=>setTimeout(resolve,30));
  if(!state.noScroll||!state.iconsLoaded||!state.pasteEnabled||!state.rowsSpaced||state.preview!=='Saved earlier transcript'||!state.model.includes('Cohere Nano')||
    !languageState.selected||!languageState.noScroll||
    !actions.some(a=>a.action==='microphone-open')||
    !actions.some(a=>a.action==='language-open')||
    !actions.some(a=>a.action==='language-select'&&a.value==='hinglish')||
    !actions.some(a=>a.action==='microphone-select'&&a.value?.name==='Test Mic')||
    !actions.some(a=>a.action==='settings'))throw Error('OSD menu or microphone panel failed: '+JSON.stringify(state));
  fs.writeFileSync(path.join(__dirname,'.osd-smoke-result'),'PASS');
  console.log('OSD menu, downloaded icons, separate microphone panel, dock preview, and pill transition passed.');
  app.quit();
}).catch(error=>{fs.writeFileSync(path.join(__dirname,'.osd-smoke-result'),'FAIL: '+error.stack);console.error(error);app.exit(1)});
