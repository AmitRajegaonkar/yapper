// Run with: node_modules/.bin/electron overlay-loading-smoke.js
const {app,BrowserWindow,ipcMain}=require('electron');
const path=require('node:path');
const assert=require('node:assert/strict');
ipcMain.handle('yapper:snapshot',()=>({ready:false,state:'loading',language:'english'}));
app.whenReady().then(async()=>{
  const win=new BrowserWindow({show:false,width:72,height:32,frame:false,
    webPreferences:{preload:path.join(__dirname,'preload.js'),contextIsolation:true}});
  await win.loadFile(path.join(__dirname,'overlay.html'));
  for(const dock of ['bottom','left','right']){
    win.setSize(...(dock==='bottom'?[72,32]:[32,72]));
    for(const state of ['loading','idle','error']){
      win.webContents.send('yapper:status',{ready:state==='idle',state,dock,language:'hinglish'});
      await new Promise(resolve=>setTimeout(resolve,280));
      const result=await win.webContents.executeJavaScript(`(()=>{
        const pill=document.querySelector('.bar');
        const content=document.querySelector('.loading-indicator');
        const r=pill.getBoundingClientRect();
        const c=content.getBoundingClientRect();
        return {visible:getComputedStyle(content).display!=='none',
          busy:pill.getAttribute('aria-busy'),label:pill.getAttribute('aria-label'),
          inside:c.left>=r.left&&c.top>=r.top&&c.right<=r.right&&c.bottom<=r.bottom};
      })()`);
      assert.equal(result.visible,state==='loading');
      assert.equal(result.busy,String(state==='loading'));
      if(state==='loading'){
        assert.match(result.label,/Loading Hinglish model/);
        assert.ok(result.inside,'Loading indicator must fit the '+dock+' pill');
      }
    }
  }
  console.log('Loading, ready and error indication passed on all three docks.');
  app.quit();
}).catch(error=>{console.error(error);app.exit(1)});
