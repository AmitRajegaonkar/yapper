import {build, context} from 'esbuild'
import {cpSync,writeFileSync} from 'node:fs'

cpSync('public','dist',{recursive:true})
const config = {
  entryPoints:['app.jsx'], bundle:true, jsx:'automatic', minify:true,
  define:{'process.env.NODE_ENV':'"production"'}
}
await build({...config,platform:'node',format:'esm',outfile:'.cache/page.mjs',packages:'external'})
const {default:App} = await import('./.cache/page.mjs')
const {renderToString} = await import('react-dom/server')
const {createElement} = await import('react')
const html = renderToString(createElement(App))
writeFileSync('dist/index.html',`<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Yapper — Local voice dictation for Windows</title>
<meta name="description" content="Dictate in English or Hinglish directly into your Windows apps. Free, open-source speech recognition that runs on your PC.">
<link rel="stylesheet" href="./style.css"><script defer src="./app.js"></script>
</head><body><div id="root">${html}</div></body></html>`)
await build({...config,entryPoints:['client.jsx'],outfile:'dist/app.js'})
if(process.argv.includes('--serve')){
  const ctx = await context({entryPoints:['client.jsx'],jsx:'automatic',bundle:true,outfile:'dist/app.js'})
  const {port} = await ctx.serve({servedir:'dist',host:'127.0.0.1',port:5173})
  console.log('http://127.0.0.1:'+port)
}
