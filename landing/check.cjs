const {chromium}=require('playwright-core')
const assert=require('node:assert/strict')
;(async()=>{
 const browser=await chromium.launch({channel:'msedge'})
 try{
 for(const width of [1440,390,320,768]){
 const page=await browser.newPage({viewport:{width,height:1000},deviceScaleFactor:.7,reducedMotion:'reduce'})
 const errors=[]
 page.on('pageerror',error=>errors.push(error.message))
 await page.goto(require('node:url').pathToFileURL(__dirname+'/dist/index.html').href)
 await page.evaluate(()=>document.fonts.ready)
 await page.screenshot({path:'.cache/'+width+'.png'})
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width)
 await page.getByText('Download for Windows').click()
 await page.getByText('Close',{exact:true}).click({timeout:2000})
 if(width<721)await page.locator('.menu').click()
 await page.locator('nav a').last().click()
 await page.locator('summary').first().click()
 assert.equal(await page.locator('details[open]').count(),1)
 assert.deepEqual(errors,[])
 await page.close()
 console.log(width,'passed')
 }
 }finally{await browser.close()}
})()
