const $ = id => document.getElementById(id);
const api = window.yapper;
const paths = {
 wave:'M2 10v4m4-8v12m4-15v18m4-14v10m4-12v14m4-9v4',
 home:'M3 10l9-8 9 8v11h-6v-7H9v7H3Z',
 chart:'M3 3v18h18M8 16V9m5 7V4m5 12v-5',
 book:'M5 3h15v18H5a2 2 0 0 1 0-4h15M3 19V5q0-2 2-2m3 5h7',
 pen:'M4 16 17 3l4 4L8 20l-5 1Zm10-10 4 4',
 gear:'M3 6h5m4 0h9M3 18h10m4 0h4M8 3h4v6H8Zm5 12h4v6h-4Z',
 search:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0ZM15 15l6 6',
 calendar:'M3 5h18v16H3ZM7 3v4m10-4v4M3 10h18',
 copy:'M9 9h12v12H9ZM5 15H3V3h12v2',
 delete:'M3 6h18M6 6l1 15h10l1-15M9 6V3h6v3m-5 4v7m4-7v7',
 clock:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM12 6v6l4 2',
 flame:'M12 22C3 22 1 13 7 7q0 4 3 4c-1-3 3-5 2-9 10 7 11 19 0 20Z'
};
const icon = name => '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="'+paths[name]+'"/></svg>';
document.querySelectorAll('[data-icon]').forEach(el=>el.insertAdjacentHTML('afterbegin',icon(el.dataset.icon)));
const titles = {general:'Settings',system:'Settings',privacy:'Settings',dictionary:'Dictionary',snippets:'Snippets',writing:'Writing style'};
const descriptions = {
  general:'Choose how Yapper listens and inserts your words.',
  system:'Control startup, the floating bar, and the local speech engine.',
  privacy:'Decide which dictations stay on this computer.',
  dictionary:'Keep names and technical terms accurate in your dictations.',
  snippets:'Save phrases that expand into text you use often.',
  writing:'Shape how your spoken words become finished text.'
};
const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)');
let activePage = null, pageAnimation = null, insightAnimations = [];
let insightDataReady = false, pendingInsightEntrance = false;
function finishInsightMotion() {
  for (const animation of insightAnimations) animation.cancel();
  insightAnimations = [];
  $('heat-tooltip').hidden = true;
}
reduceMotion.addEventListener('change', () => { if (reduceMotion.matches) { finishInsightMotion(); pageAnimation?.cancel(); pendingInsightEntrance = false; } });
function playInsights() {
  pendingInsightEntrance = false;
  if (reduceMotion.matches || activePage !== 'insights') return;
  finishInsightMotion();
  const easing = 'cubic-bezier(.23,1,.32,1)';
  for (const metric of document.querySelectorAll('#stats .metric div')) {
    const value = metric.getAttribute('aria-label') || metric.textContent;
    metric.setAttribute('aria-label', value);
    metric.replaceChildren(...Array.from(value).map((char, index) => {
      if (!/\d/.test(char)) return document.createTextNode(char);
      const slot = document.createElement('span'); slot.className = 'odometer-slot'; slot.setAttribute('aria-hidden','true');
      const reel = document.createElement('span'); reel.className = 'odometer-reel';
      for (let digit=0; digit<=Number(char); digit++) { const cell=document.createElement('span');cell.textContent=digit;reel.append(cell); }
      reel.style.transform=`translateY(-${Number(char)}em)`;
      slot.append(reel);
      insightAnimations.push(reel.animate([{transform:'translateY(0)'},{transform:reel.style.transform}],{duration:560+index*45,easing,fill:'backwards'}));
      return slot;
    }));
  }
  // Reveal complete columns of the calendar in chronological order, with a
  // small overlap between columns. The data itself stays at its final values.
  Array.from($('heat').children).forEach((cell, index) => {
    const column = Math.floor(index / 7);
    insightAnimations.push(cell.animate([{opacity:0,transform:'scale(.88)'},{opacity:1,transform:'scale(1)'}],
      {duration:240,delay:column*30,easing,fill:'backwards'}));
  });
  const series = $('plot').querySelector('.chart-series');
  if (series) insightAnimations.push(series.animate(
    [{clipPath:'inset(0 100% 0 0)'},{clipPath:'inset(0 0 0 0)'}],{duration:690,easing}));
}
function navigate(page, pointer = false) {
  const changed = activePage !== null && activePage !== page;
  if (changed) { finishInsightMotion(); pageAnimation?.cancel(); pendingInsightEntrance = false; }
  for (const id of ['home','insights',...Object.keys(titles)]) $(id).hidden = page !== id;
  $('preferences').hidden = !titles[page];
  $('home-filters').hidden = page !== 'home';
  $('page-scroll').classList.toggle('home-active', page === 'home');
  $('heading').textContent = titles[page] || '';
  $('pageDescription').textContent = descriptions[page] || '';
  document.querySelector('nav').hidden = titles[page] !== 'Settings';
  document.querySelectorAll('[data-page]').forEach(el=>el.classList.toggle('active',el.dataset.page===page));
  $('settingsNav').classList.toggle('active',titles[page]==='Settings');
  activePage = page;
  if (changed && pointer && !reduceMotion.matches) {
    const target = titles[page] ? $('preferences') : $(page);
    pageAnimation = target.animate([{opacity:.85},{opacity:1}],{duration:180,easing:'cubic-bezier(.23,1,.32,1)'});
    if (page === 'insights') { if (insightDataReady) playInsights(); else pendingInsightEntrance = true; }
  }
  if (changed || !pointer) $('page-scroll').scrollTop = 0;
}
document.querySelectorAll('[data-page]').forEach(el=>el.onclick=event=>navigate(el.dataset.page,event.detail > 0));
api.onNavigate(page => {
  navigate(page);
  if (page === 'home') $('search').focus({preventScroll:true});
});
navigate(location.hash.slice(1)||'home');
if (activePage === 'home') $('search').focus({preventScroll:true});

const iso = date => [date.getFullYear(),String(date.getMonth()+1).padStart(2,'0'),String(date.getDate()).padStart(2,'0')].join('-');
function ago(n) {
  const d=new Date();
  d.setDate(d.getDate()-n);
  return iso(d);
}
const pretty = day => new Date(day+'T12:00:00').toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric'});
const num = n=>n.toLocaleString();
function metrics(id, cards) {
  $(id).innerHTML=cards.map(([name,value,caption,symbol])=>
    '<div class="metric"><span class="row">'+name+icon(symbol)+'</span><div>'+value+'</div><small>'+caption+'</small></div>').join('');
}

const typingBenchmark = 52;
function volumeFact(words) {
  if (words >= 50000) return 'A novel-length writing milestone.';
  if (words >= 10000) return 'Enough words for a short book.';
  if (words >= 1500) return 'At least a long magazine article.';
  if (words >= 500) return 'Enough for a short blog post.';
  return '';
}
function durationLabel(seconds) {
  if (seconds >= 3600) return (seconds / 3600).toFixed(1) + ' h';
  if (seconds >= 60) return Math.round(seconds / 60) + ' min';
  return Math.round(seconds) + ' s';
}
function speedFact(wpm) {
  if (wpm > 78) return `${(wpm / typingBenchmark).toFixed(1)}× study average · above the study's top-10% typing threshold.`;
  if (wpm >= typingBenchmark) return `${(wpm / typingBenchmark).toFixed(1)}× the study's average keyboard speed.`;
  return '';
}
let days=[];
function insights() {
  finishInsightMotion();
  const totals={words:0,seconds:0,clips:0};
  let previous,run=0,best=0;
  const counts=new Map();
  for(const d of days){
    for(const key of Object.keys(totals)) totals[key]+=d[key];
    const day=Date.parse(d.day)/86400000;
    run=day===previous+1 ? run+1 : 1;
    best=Math.max(run,best);
    previous=day;
    counts.set(d.day,d.words);
  }
  const {words,seconds,clips}=totals;
  const streak=counts.has(ago(0))||counts.has(ago(1)) ? run : 0;
  const wpm=seconds ? 60*words/seconds : 0;
  const speed=seconds ? num(Math.round(wpm)) : '—';
  const cards=[
    ['Words dictated',num(words),'All time','book'],
    ['Dictations',num(clips),num(counts.get(ago(0))||0)+' words today','wave'],
    ['Current streak',streak+(streak===1?' day':' days'),'Longest · '+best+' days','flame'],
    ['Dictation speed',speed,'Words per minute','chart']
  ];
  metrics('summary',cards);
  metrics('stats',[cards[2],cards[0],cards[1],cards[3]]);
  const savedSeconds = words / typingBenchmark * 60 - seconds;
  const facts = [];
  const pace = seconds && words >= 50 ? speedFact(wpm) : '';
  if (pace) facts.push(['chart', pace]);
  if (words >= 50 && seconds && savedSeconds >= 60) facts.push(['clock', `About ${durationLabel(savedSeconds)} of typing time saved.`]);
  if (words) facts.push(['book', volumeFact(words) || `About ${num(words * 5)} keystrokes spared.`]);
  $('recap').hidden = !facts.length;
  $('recap-facts').replaceChildren(...facts.map(([symbol, text]) => {
    const item = document.createElement('div');
    item.className = 'recap-fact';
    item.innerHTML = icon(symbol);
    const copy = document.createElement('span');
    copy.textContent = text;
    item.append(copy);
    return item;
  }));
  const series=Array.from({length:112},(_,i)=>{const day=ago(111-i);return {day,n:counts.get(day)||0}});
  const heatLevel=n=>n===0 ? 0 : n<=200 ? 1 : n<=450 ? 2 : n<900 ? 3 : 4;
  const months = $('heat-months'); months.replaceChildren();
  let previousMonth = '';
  for (let column = 0; column < 16; column++) {
    const date = new Date(series[column * 7].day + 'T12:00:00');
    const month = date.toLocaleDateString('en-US',{month:'short'});
    if (month === previousMonth) continue;
    previousMonth = month;
    const label = document.createElement('span'); label.textContent = month; label.style.gridColumn = String(column + 1); months.append(label);
  }
  const heat = $('heat'); heat.replaceChildren();
  for (const [index, {day,n}] of series.entries()) {
    const cell = document.createElement('i');
    const date = new Date(day+'T12:00:00').toLocaleDateString('en-US',{weekday:'short',month:'short',day:'numeric'});
    cell.dataset.level = String(heatLevel(n));
    cell.dataset.label = `${date} · ${num(n)} ${n === 1 ? 'word' : 'words'}`;
    cell.setAttribute('aria-label', cell.dataset.label); cell.setAttribute('role','img');
    cell.tabIndex = index === series.length - 1 ? 0 : -1;
    heat.append(cell);
  }
  const period=series.slice(-Number($('range').value));
  const peak=Math.max(1,...period.map(d=>d.n));
  const points=period.map(({n},i)=>[i*400/(period.length-1),145-136*n/peak]);
  $('plot').innerHTML='<svg viewBox="0 0 400 150" preserveAspectRatio="none" role="img" aria-label="Daily word counts"><path d="M0 9H400M0 77H400M0 145H400" stroke="#383838"/>'+
    '<g class="chart-series"><polygon points="0,145 '+points.join(' ')+' 400,145" fill="#ff604516"/><polyline points="'+points.join(' ')+'" fill="none" stroke="#ff6045" stroke-width="2"/>'+
    points.map(([x,y],i)=>'<circle cx="'+x+'" cy="'+y+'" r="4" fill="#ff6045" fill-opacity="'+(period[i].n?1:0)+'"><title>'+pretty(period[i].day)+' · '+period[i].n+' words</title></circle>').join('')+
    '</g></svg><div class="row">'+pretty(period[0].day)+'<span>'+num(period.reduce((s,d)=>s+d.n,0))+' words</span>Today</div>';
  insightDataReady = true;
  if (pendingInsightEntrance) playInsights();
}
$('range').onchange=insights;
const activityGrid = $('heat');
const activityTooltip = $('heat-tooltip');
function showActivityTooltip(cell) {
  if (!cell.matches('#heat i')) return;
  activityTooltip.textContent = cell.dataset.label;
  activityTooltip.hidden = false;
  const rect = cell.getBoundingClientRect(), tip = activityTooltip.getBoundingClientRect();
  const left = Math.max(8, Math.min(innerWidth - tip.width - 8, rect.left + rect.width / 2 - tip.width / 2));
  const top = rect.top - tip.height - 7 >= 8 ? rect.top - tip.height - 7 : rect.bottom + 7;
  activityTooltip.style.left = `${left}px`; activityTooltip.style.top = `${top}px`;
}
activityGrid.addEventListener('pointerover', event => showActivityTooltip(event.target));
activityGrid.addEventListener('pointerout', () => { activityTooltip.hidden = true; });
activityGrid.addEventListener('focusin', event => showActivityTooltip(event.target));
activityGrid.addEventListener('focusout', () => { activityTooltip.hidden = true; });
activityGrid.addEventListener('keydown', event => {
  const offset = {ArrowLeft:-7,ArrowRight:7,ArrowUp:-1,ArrowDown:1}[event.key];
  if (!offset || !event.target.matches('#heat i')) return;
  event.preventDefault();
  const cells = Array.from(activityGrid.children);
  const next = cells[Math.max(0,Math.min(cells.length-1,cells.indexOf(event.target)+offset))];
  event.target.tabIndex = -1; next.tabIndex = 0; next.focus();
});
$('page-scroll').addEventListener('scroll', () => { activityTooltip.hidden = true; }, {passive:true});
window.addEventListener('resize', () => { activityTooltip.hidden = true; });
let toastTimer;
function notify(message){
  clearTimeout(toastTimer);
  $('notice').textContent=message;
  toastTimer=setTimeout(()=>$('notice').textContent='',3000);
}
async function remove(id){
  const dialog=$('history-delete-dialog');
  $('question').textContent=id==='all'?'Delete all dictations?':'Delete this dictation?';
  dialog.returnValue='';
  dialog.onclose=async()=>{
    if(dialog.returnValue==='yes') await update('delete',id);
  };
  dialog.showModal();
}
$('clear').onclick=()=>remove('all');
function updateHistoryDate(){
  const scroll=document.querySelector('.history-scroll');
  const markers=$('records').querySelectorAll('.history-day-marker');
  let current=null;
  const top=scroll.getBoundingClientRect().top;
  for(const marker of markers){
    if(!current || marker.getBoundingClientRect().top <= top + 1) current=marker;
    else break;
  }
  $('history-date').textContent=current?.dataset.label || '';
}
document.querySelector('.history-scroll').addEventListener('scroll',updateHistoryDate,{passive:true});
let editingHistory = null;
let suggestedSpelling = null;
function suggestSpelling(original, revised) {
  const words = text => text.trim().split(/\s+/u);
  const before = words(original), after = words(revised);
  while (before.length && after.length && before[0] === after[0]) { before.shift(); after.shift(); }
  while (before.length && after.length && before.at(-1) === after.at(-1)) { before.pop(); after.pop(); }
  if (!before.length || !after.length || before.length > 5 || after.length > 5) return null;
  const clean = parts => parts.join(' ').replace(/^[,.;!?]+|[,.;!?]+$/g, '');
  const from = clean(before), to = clean(after);
  if (!from || !to || from === to || from.length > 60 || to.length > 60 || /[\r\n]/.test(from+to)) return null;
  if (!/\p{L}/u.test(from) || !/\p{L}/u.test(to)) return null;
  return {from,to};
}
const historyEditor = $('history-edit-dialog');
function updateSpellingSuggestion() {
  suggestedSpelling = editingHistory ? suggestSpelling(editingHistory.body, $('history-edit-text').value) : null;
  $('history-learn-row').hidden = !suggestedSpelling;
  $('history-learn').checked = false;
  $('history-learn-label').textContent = suggestedSpelling ? `Remember “${suggestedSpelling.from}” → “${suggestedSpelling.to}”` : '';
}
function editHistory(row) {
  editingHistory = row;
  $('history-edit-text').value = row.body;
  $('history-edit-error').textContent = '';
  updateSpellingSuggestion();
  historyEditor.showModal();
}
$('history-edit-text').addEventListener('input', updateSpellingSuggestion);
$('history-edit-cancel').onclick = () => historyEditor.close();
$('history-edit-form').onsubmit = async event => {
  event.preventDefault();
  if (!editingHistory) return;
  const text = $('history-edit-text').value.trim();
  if (!text) return;
  const rule = $('history-learn').checked ? suggestedSpelling : null;
  const submit = event.submitter;
  if (submit) submit.disabled = true;
  try {
    await api.library('edit', {id:editingHistory.id, original:editingHistory.body, text});
    if (rule) api.command({command:'learn_spelling', ...rule});
    historyEditor.close();
    notify(rule ? 'Dictation saved. Dictionary correction submitted.' : 'Dictation saved.');
    await refresh();
  } catch (error) { $('history-edit-error').textContent = error.message; }
  finally { if (submit) submit.disabled = false; }
};
function append(row){
  const date=new Date(row.created);
  const key=iso(date);
  if(!$('day-'+key)){
    const heading=document.createElement('div');
    heading.id='day-'+key;
    heading.className='history-day-marker';
    heading.dataset.label=key===ago(0)?'Today':key===ago(1)?'Yesterday':pretty(key);
    $('records').append(heading);
  }
  const el=document.createElement('article');
  el.innerHTML='<time></time><p></p><div class="actions"><button title="Edit" aria-label="Edit">'+icon('pen')+'</button><button title="Copy" aria-label="Copy">'+icon('copy')+'</button><button title="Delete" aria-label="Delete">'+icon('delete')+'</button></div>';
  el.querySelector('time').textContent=date.toLocaleTimeString('en-US',{hour:'numeric',minute:'2-digit'});
  el.querySelector('p').textContent=row.body;
  const [edit,copy,del]=el.querySelectorAll('button');
  edit.onclick=()=>editHistory(row);
  copy.onclick=async()=>{await api.library('copy',row.body);notify('Copied to clipboard')};
  del.onclick=()=>remove(row.id);
  $('records').append(el);
}
let version=0,cursor;
async function refresh(more=false){
  const request=++version;
  const query=$('search').value.trim(),day=$('date').value;
  $('dateButton').innerHTML=icon('calendar')+pretty(day||ago(0));
  $('reset').hidden=!(query||day);
  try{
    const data=await api.library('read',{query,day,before:more?cursor:null});
    if(request!==version)return;
    for(const [id,value] of Object.entries({bar:data.showBar,login:data.login,sounds:data.sounds,save:data.keepHistory})) $(id).checked=value;
    if(data.unavailable) throw Error('History unavailable');
    days=data.days;
    insights();
    if(!more)$('records').replaceChildren();
    data.rows.forEach(append);
    cursor=data.rows.at(-1)?.id;
    $('more').hidden=!data.more;
    if(!more&&!data.rows.length){
      $('records').innerHTML='<div class="empty">'+icon('wave')+(query||day?
        '<h2>No matching dictations</h2><p>Try another phrase or date.</p>':
        data.keepHistory?'<h2>Your first dictation starts here</h2><p>Click a text field, hold <strong style="display:inline;margin:0;font-size:inherit" id="shortcut"></strong> and speak. Release to insert.</p>':
        '<h2>Saving history is off</h2><button id="enable">Manage history</button>')+'</div>';
      if($('enable'))$('enable').onclick=()=>navigate('privacy');
      updateHistoryShortcutLabel();
    }
    if(!more) document.querySelector('.history-scroll').scrollTop=0;
    updateHistoryDate();
  }catch{ $('records').textContent='Could not load local history.'; updateHistoryDate(); notify('History unavailable'); }
}
function updateHistoryShortcutLabel(){
  const binding = currentBindings().hold[0] || currentBindings().toggle[0];
  if($('shortcut'))$('shortcut').textContent=binding ? shortcutLabel(binding) : 'your shortcut';
}
api.onStatus(updateHistoryShortcutLabel);
async function update(action,value){
  try{await api.library(action,value)}catch{notify('Could not save changes')}
  await refresh();
}
for(const id of ['bar','sounds','login','save'])$(id).onchange=()=>update(id,$(id).checked);
$('more').onclick=()=>refresh(true);
$('dateButton').onclick=()=>$('date').showPicker();
$('date').onchange=$('search').oninput=()=>{navigate('home');refresh()};
$('reset').onclick=()=>{$('date').value=$('search').value='';refresh()};
api.onLibrary(()=>refresh());
let today=ago(0);
setInterval(()=>{if(today!==ago(0)){today=ago(0);refresh()}},60000);
refresh();

const displayName = $('displayName');
api.onSettingsRestored(async () => {
  nameEdited = false;
  displayName.value = await api.profileName() || '';
  localStorage.setItem('displayName', displayName.value);
  personalize();
  await refresh();
});
function personalize(){
  const name=displayName.value.trim().toLowerCase().replace(/(^|[\s-])\p{L}/gu, match => match.toUpperCase());
  document.querySelector('#home h1').textContent=name?'Welcome back, '+name:'Welcome back';
  document.querySelector('.avatar').textContent=Array.from(name)[0]?.toUpperCase()||'Y';
}
displayName.value=localStorage.getItem('displayName')??'';
let nameEdited = false;
api.profileName().then(name => {
  if (nameEdited) return;
  if (name !== null) displayName.value = name;
  personalize();
}).catch(console.error);
displayName.oninput=()=>{
  nameEdited = true;
  localStorage.setItem('displayName',displayName.value);
  api.profileName(displayName.value).catch(console.error);
  personalize();
};
displayName.onblur=()=>{
  displayName.value=displayName.value.trim().toLowerCase().replace(/(^|[\s-])\p{L}/gu, match => match.toUpperCase());
  personalize();
};
for (const action of ['export','import']) {
  $(`history-${action}`).onclick = async () => {
    try { const result=await api.historyBackup(action); if(result){notify(result); await refresh();} }
    catch(error){notify(error.message);}
  };
}
personalize();
