import {useState,useRef} from 'react'
import {ArrowDown, AudioLines, BookOpen, CalendarDays, ChartNoAxesColumn, ClipboardPaste, Copy, Flame, House, Languages, LockKeyhole, Menu, Mic, PenLine, Plus, Search, Settings, Sparkles, Trash2, X, Gauge, Keyboard, MousePointer2} from 'lucide-react'

const links = {download:'https://github.com/AmitRajegaonkar/yapper/releases/download/version_1.1/Yapper-Setup.exe', github:'https://github.com/AmitRajegaonkar/yapper', contact:'#contact', privacy:'#privacy'}
const nav = [['Features','features'],['How it works','how'],['FAQ','faq']]
const features = [
  [LockKeyhole,'Private by design','Speech recognition runs on your PC. Once your models are installed, you can dictate offline and your audio stays on your device.'],
  [Languages,'English and Hinglish','Choose English for everyday dictation or Hinglish for a mix of Hindi and English written in the Latin alphabet.'],
  [Sparkles,'Cleaner sentences','Optional on-device cleanup removes fillers, adds punctuation and handles spoken corrections. Pick a formal or casual writing style.'],
  [BookOpen,'Your own vocabulary','Teach Yapper the names and technical terms you use. Set spelling rules and keep reusable text in your snippets.'],
  [Mic,'Controls within reach','Dock the waveform at the bottom or either side of your screen. Switch microphones, change shortcuts or choose your compute device.'],
  [ChartNoAxesColumn,'History and insights','Find past dictations by date or keyword, then copy or delete them. See your word count, streak and dictation speed over time.']
]
const steps = [
  [MousePointer2,'Place your cursor','Click where you want to write, whether it’s an email, a chat or a document.'],
  [Keyboard,'Hold Left Ctrl and speak','Watch the floating waveform respond as you talk. For hands-free recording, double-tap Left Ctrl instead.'],
  [AudioLines,'Release to insert','Let go of the key or double-tap again. Yapper transcribes your speech locally and inserts the text at your cursor.']
]
const questions = [
  ['Is Yapper free?','Yes. Yapper is open source under the MIT license. There’s no subscription or per-minute charge.'],
  ['What do I need to get started?','You’ll need a Windows PC, a microphone and an internet connection for initial setup. Download the Windows installer and follow the setup wizard to choose a language, microphone and shortcut.'],
  ['Can I use Yapper without the internet?','Yes. Download your speech model and any optional cleanup model first. Both transcription and cleanup then run on your PC.'],
  ['How does Hinglish work?','Choose Hinglish in Settings to use Whisper Tiny. You can mix Hindi and English in one sentence and get text like “Kal meeting at three hai.” English mode uses Moonshine.'],
  ['What happens if an app won’t accept the text?','Yapper puts the transcript on your clipboard and shows a card with a Copy button. You can also copy the last transcript from the tray menu.'],
  ['Where can I find my previous dictations?','Open Home from the Windows system tray. Your transcript history is stored locally, and you can search, copy or delete individual entries.']
]

function Waves(){
  return <div className="waves" aria-hidden="true">{['left','right'].map(side=>
    <svg key={side} viewBox="0 0 520 370" preserveAspectRatio="none">
      <defs><linearGradient id={side}><stop stopColor="#ff582f"/><stop offset=".48" stopColor="#ff7959"/><stop offset="1" stopColor="#ffad83" stopOpacity="0"/></linearGradient></defs>
      {Array.from({length:46},(_,i)=>{
        const t=i/45
        return <path key={i} fill="none" stroke={'url(#'+side+')'} strokeWidth=".95" opacity=".64"
          d={`M-20 ${80+205*t} C95 ${-85+370*t} 108 ${410-380*t} 225 ${260-142*t} S342 ${96+200*t} 525 194`}/>
      })}
    </svg>)}</div>
}

function Pill(){
  return <div className="pill" aria-label="Dictation bar preview">
    <Mic size={17}/><span>{[4,9,6,13,22,10,16,8,5,12,19,26,15,8,13,5,10,17,9,5,12,6].map((h,i)=><i key={i} style={{height:h}}/>)}</span>
    <small>0:08</small>
  </div>
}

const stats = [[BookOpen,'Words dictated','12,480'],[AudioLines,'Dictations','326'],[Flame,'Current streak','7 days'],[Gauge,'Dictation speed','148 wpm']]
function Preview(){
  return <figure className="wall" aria-label="Yapper dashboard preview with example data">
    <div className="window">
      <aside><div className="logo"/>{[ [House,'Home'],[ChartNoAxesColumn,'Insights'],[BookOpen,'Dictionary'],[ClipboardPaste,'Snippets'],[PenLine,'Writing style'],[Settings,'Settings'] ].map(([Icon,name])=><span key={name}><Icon/>{name}</span>)}</aside>
      <div className="home">
        <div className="toolbar"><strong>Home</strong><span><Search/>Search dictations</span><CalendarDays/><b>Y</b></div>
        <div className="stats">{stats.map(([Icon,label,value])=><div key={label}><span><Icon/>{label}</span><strong>{value}</strong></div>)}</div>
        <div className="history"><strong>Today</strong>
          {['Can you send me the notes from this morning’s meeting?','Kal lunch ke baad let’s review the new designs.','I’ll share the final draft by Friday afternoon.'].map((line,i)=><div key={line}><small>{['11:24 AM','10:02 AM','9:35 AM'][i]}</small>{line}<Copy/><Trash2/></div>)}
        </div>
      </div>
    </div>
    <figcaption>Dashboard preview · Sample data</figcaption>
  </figure>
}
function Cards({items}){
  return <div className="cards">{items.map(([Icon,title,body],i)=><article key={title}><Icon/>{items===steps && <small>0{i+1}</small>}<h3>{title}</h3><p>{body}</p></article>)}</div>
}
function Brand(){return <a href="#top" className="logo" aria-label="Yapper home"/>}
function Navigation({close}){return <nav>{nav.map(([label,id])=><a key={id} href={'#'+id} onClick={close}>{label}</a>)}</nav>}

export default function App(){
  const [open,setOpen]=useState(false)
  const [notice,setNotice]=useState('')
  const dialog=useRef()
  function destination(key){
    const href=links[key]
    return {href,onClick:e=>{
      if(!href.startsWith('#'))return
      e.preventDefault()
      setOpen(false)
      setNotice({download:'The Windows installer isn’t available yet.',github:'The GitHub link is coming soon.',contact:'Contact details are coming soon.',privacy:'The privacy page is coming soon.'}[key])
      dialog.current.showModal()
    }}
  }
  return <div id="top" onKeyDown={e=>{if(e.key==='Escape')setOpen(false)}}>
    <header className={open?'open':''}>
      <Brand/><Navigation close={()=>setOpen(false)}/>
      <a className="button" {...destination('download')}>Download <ArrowDown size={16}/></a>
      <button className="menu" aria-label="Toggle menu" aria-expanded={open} onClick={()=>setOpen(!open)}>{open?<X/>:<Menu/>}</button>
    </header>
    <main>
      <div className="hero">
        <Waves/><Pill/>
        <h1>Speak naturally.<br/><em>Write anywhere.</em></h1>
        <p>Free, offline voice dictation for Windows.<br/>Speak in English or Hinglish and type in any app.</p>
        <div className="actions">
          <a className="button" {...destination('download')}><svg width="17" height="17" viewBox="0 0 17 17" fill="currentColor"><path d="M0 0h8v8H0zm9 0h8v8H9zM0 9h8v8H0zm9 0h8v8H9z"/></svg>Download for Windows</a>
          <a className="button secondary" {...destination('github')}><svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor"><path d="M12 .5a12 12 0 0 0-3.8 23.4c.6.1.8-.3.8-.6V21c-3.4.7-4.1-1.4-4.1-1.4-.5-1.4-1.3-1.8-1.3-1.8-1.1-.7.1-.7.1-.7 1.2.1 1.8 1.2 1.8 1.2 1 1.9 2.8 1.3 3.5 1 .1-.8.4-1.3.8-1.6-2.7-.3-5.5-1.3-5.5-6a4.7 4.7 0 0 1 1.3-3.2c-.1-.3-.6-1.5.1-3.2 0 0 1-.3 3.3 1.2a11.6 11.6 0 0 1 6 0c2.3-1.5 3.3-1.2 3.3-1.2.7 1.7.2 2.9.1 3.2a4.7 4.7 0 0 1 1.3 3.2c0 4.7-2.8 5.7-5.5 6 .4.4.8 1.1.8 2.2v3.4c0 .3.2.7.8.6A12 12 0 0 0 12 .5"/></svg>GitHub</a>
        </div>
      </div>
      <Preview/>
      <section id="features"><h2>Features</h2><Cards items={features}/></section>
      <section id="how"><h2>How it works</h2><Cards items={steps}/></section>
      <section id="faq"><h2>Frequently asked questions</h2>{questions.map(([q,a])=><details key={q}><summary>{q}<Plus/></summary><p>{a}</p></details>)}</section>
    </main>
    <footer><Brand/><span>© 2026 Yapper</span>{['github','privacy','contact'].map(key=><a key={key} {...destination(key)}>{key==='github'?'GitHub':key}</a>)}</footer>
    <dialog ref={dialog} aria-labelledby="notice"><p id="notice">{notice}</p><button className="button" onClick={()=>dialog.current.close()}>Close</button></dialog>
  </div>
}
