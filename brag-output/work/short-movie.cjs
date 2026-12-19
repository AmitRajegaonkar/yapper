const {chromium}=require('../../landing/node_modules/playwright-core')
const {spawn}=require('child_process'),{once}=require('events'),path=require('path')
const ff=require('../../build/promo-tools/node_modules/@ffmpeg-installer/ffmpeg').path
process.chdir(__dirname)
async function run(){
 const browser=await chromium.launch({channel:'msedge'})
 try{
 const p=await browser.newPage({viewport:{width:1920,height:1080}})
 await p.goto(require('url').pathToFileURL(path.resolve('../../landing/dist/index.html')).href)
 await p.evaluate(async()=>{
  const el=s=>document.querySelector(s)
  const html=s=>el(s).outerHTML
  const waves=html('.waves'),pill=html('.pill'),wall=html('.wall')
  const logo='<div class="logo"></div>'
  document.body.innerHTML=`<style>
  *{transition:none!important}body{overflow:hidden}
  .scene{width:1920px;height:1080px;position:absolute;display:none;flex-direction:column;align-items:center;justify-content:center;text-align:center;gap:55px}
  .waves{inset:210px 0 auto;height:660px;z-index:0}
  .waves svg{width:28%}
  .scene>*:not(.waves){position:relative}
  .logo{width:540px}
  .pill{margin:0;transform:scale(2.45);height:50px}
  .pill i{transform-origin:center}
  h2{font-size:133px;margin:0;line-height:1.14}
  .note{font:500 45px 'Segoe UI';color:#ddd}
  .tag{font:25px Akira;letter-spacing:3px;color:var(--accent)}
  .top{position:absolute!important;top:68px;left:90px;width:203px}
  .desk{background:radial-gradient(ellipse at 0 100%,#f64a21,transparent 62%),linear-gradient(125deg,#ff8953,#ffca9a 34%,#baa1e0 65%,#4966c9)}
  .box{background:#111;width:1540px;border-radius:56px;padding:75px 95px;text-align:left;box-shadow:0 42px 110px #17092855}
  .options{display:flex;align-items:center;gap:28px;font-size:37px;color:#aaa}
  .options span{padding:12px 30px;border-radius:50px;background:#252525}
  .options .on{background:#ff6045;color:#111}
  .field{background:#222;border:2px solid #444;border-radius:24px;min-height:180px;padding:47px 38px;font-size:56px;white-space:nowrap;margin:54px 0}
  .cursor{border-right:4px solid coral}
  .row{display:flex;align-items:center;justify-content:space-between;height:92px;font-size:44px}
  .row .pill{transform:scale(1.7);transform-origin:right}
  kbd{font:600 38px 'Segoe UI';border-radius:15px;padding:9px 23px;background:#333;box-shadow:0 6px #555}
  .clean{width:1550px;text-align:left;font:60px 'Segoe UI';border-top:2px solid #383838;padding:37px 0}
  .clean small{display:block;font-size:32px;color:#aaa;margin-bottom:18px}
  .clean:last-child{color:var(--accent)}
  .wall{width:1460px;margin:0;padding:50px 65px 64px}
  .history div{font-size:1.44cqw}
  .dashboard{gap:35px}
  .dashboard h2{font-size:100px}
  .lock{width:147px;height:147px;color:#ff6045}
  </style>
  <div class="scene">${waves}${logo}<h2>Speak.<br><em>It types.</em></h2>${pill}</div>
  <div class="scene desk"><div class="box"><div class="options"><span>English</span><span>Hinglish</span></div><div class="field"><span class="typed"></span><span class="cursor"></span></div><div class="row"><div id="hint"></div>${pill}</div></div></div>
  <div class="scene"><div class="logo top"></div><h2>Optional <em>cleanup.</em></h2><div class="clean"><small>You say</small><span id="filler">Um, </span>kal lunch ke baad milte hain</div><div class="clean"><small>Yapper writes</small>Kal lunch ke baad milte hain.</div></div>
  <div class="scene dashboard"><h2>Search your <em>dictations.</em></h2>${wall}</div>
  <div class="scene">${waves}<svg class="lock" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><rect x="4" y="10" width="16" height="12" rx="3"/><path d="M7 10V7a5 5 0 0110 0v3M12 15v2"/></svg><h2>Your audio<br><em>stays local.</em></h2><div class="note">Offline after setup.</div></div>
  <div class="scene">${waves}${logo}<h2>Free and<br><em>open source.</em></h2><div class="note">github.com/AmitRajegaonkar/yapper</div></div>`
  const scenes=[...document.querySelectorAll('.scene')]
  scenes.forEach((s,i)=>{
   s.style.display='flex'
   s.querySelectorAll('linearGradient').forEach(g=>{
    g.id+=i
    g.closest('svg').querySelectorAll('path').forEach(path=>path.setAttribute('stroke','url(#'+g.id+')'))
   })
  })
  await document.fonts.ready
  window.frame=t=>{
   const i=[1.5,4.5,6.5,8.5,10,12].findIndex(x=>t<x),u=(t-[0,1.5,4.5,6.5,8.5,10][i])*[1,1.5,2.6,2,1.5,1.5][i]
   const ease=x=>1-Math.pow(1-Math.min(1,Math.max(0,x)),4)
   scenes.forEach((s,j)=>s.style.display=i===j?'flex':'none')
   const s=scenes[i]
   for(const [j,node] of [...s.children].entries()){
    if(node.matches('.waves,.top'))continue
    const progress=ease((u-.055*j)/.52)
    node.style.translate='0 '+(38*(1-progress)-u*3)+'px'
    node.style.scale=String(.955+.045*progress+.008*u)
   }
   s.querySelectorAll('.waves svg').forEach((svg,k)=>svg.style.scale='1 '+(1+.13*Math.sin(4*t+k)))
   s.querySelectorAll('.pill i').forEach((b,j)=>b.style.transform='scaleY('+(i===1&&u>=1.8?.14:.65+.42*Math.sin(t*14+j*1.2)+.17*Math.cos(j+t*5))+')')
   s.querySelectorAll('.pill small').forEach(b=>b.textContent='0:0'+Math.min(2,Math.floor(t- (i===1?1.5:0))))
   if(i===1){
    s.querySelectorAll('.options span').forEach((n,j)=>n.classList.toggle('on',j===Number(u>.35)))
    el('#hint').innerHTML=u<1.8?'Hold <kbd>Left Ctrl</kbd> and speak':'Release to insert'
    el('.typed').textContent=u<1.8?'':'Um, kal lunch ke baad milte hain'
    el('.row .pill').style.opacity=1-ease((u-1.8)/.3)
   }
   if(i===2){
    el('#filler').style.textDecoration=u>.65?'line-through #ff6045':'none'
    const result=el('.clean:last-child')
    result.style.opacity=ease((u-1)/.35)
    result.style.translate='0 '+(50*(1-ease((u-1)/.45)))+'px'
   }
   if(i===3){
    s.querySelectorAll('.history div').forEach((r,k)=>r.style.opacity=ease((u-.23*k)/.5))
    const search=el('.toolbar span')
    search.style.outline=u>1?'3px solid coral':'none'
    search.lastChild.textContent=u>1?'lunch'.slice(0,Math.floor((u-1)*7)):'Search dictations'
    s.querySelectorAll('.history div').forEach((r,k)=>r.style.display=u>1.75&&k!==1?'none':'flex')
    el('.window').style.minHeight='620px'
   }
  }
 })
 async function capture(t){
  await p.evaluate(t=>window.frame(t),t)
  return p.screenshot({type:'jpeg',quality:94})
 }
 if(!process.argv.includes('--render')){
  for(const [i,t] of [1,1.65,2.5,3.8,4.7,5.3,6.7,7.8,8.65,9.5,10.2,11].entries())
   require('fs').writeFileSync('short-shot'+i+'.jpg',await capture(t))
  return
 }
 const enc=spawn(ff,['-loglevel','error','-y','-f','image2pipe','-framerate','30','-vcodec','mjpeg','-i','-','-i','short.wav','-c:v','libx264','-preset','veryfast','-crf','16','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-movflags','+faststart','../yapper-12s.mp4'],{stdio:['pipe','inherit','inherit']})
 const done=once(enc,'close')
 for(let f=0;f<360;f++){
  const jpg=await capture(f<45?1+f/90:f/30)
  if(!f)require('fs').writeFileSync('../yapper-12s.jpg',jpg)
  if(!enc.stdin.write(jpg))await once(enc.stdin,'drain')
  if(f%120===0)console.log(f)
 }
 enc.stdin.end()
 if((await done)[0])throw Error('Encoding failed')
 }finally{await browser.close()}
}
run()
