'use strict';
const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const { readFile } = require('node:fs/promises');
const { resolve } = require('node:path');
const { pathToFileURL } = require('node:url');

// Golden RGB bytes for each effect on the unmodified Double Orbit palette
// at 20% brightness and 2 seconds per color, from the original editor.
const hashes = {
  orbit:'b29485b6b6f066a975a4fbd1b2149747d384519f4f3d84e494594b1d6de0dfca',
  sparks:'48eb8649595779c936786a67890969bf61e95a3fc387677f08b1793de88f98f2',
  wash:'43792c41e90fb19d63a8db77fa5622325a7e2666eb3351fa516f3b47ced317b5',
  chase:'c88043a4ed0562041bea04ae8bae2c11699f150ccee74569af832ee8911bd72f',
  aurora:'15dbc9c4d5cebab9626c16fb3c29fddeb10ddd5ddbbfef206afaf6f069cf1d9a',
  comet:'04afea8bea20d934f0fa674d6eb2f7598758170c6152c0c75d5bb277727d92dc',
  mirror:'e768b57d6ba97695c0c25856e7af4f04f52897a277f41bbbaaee18632258b9d7'
};

async function check(page) {
  const text = s=>page.locator(s).textContent();
  const click = s=>page.locator(s).click();
  const slider = (s,n)=>page.locator(s).evaluate((node,value)=>{
    node.value = value;
    node.dispatchEvent(new Event('input',{bubbles:true}));
  },n);
  const download = async selector => {
    const [file]=await Promise.all([page.waitForEvent('download'),click(selector)]);
    const data=JSON.parse(await readFile(await file.path(),'utf8'));
    await file.delete();
    return data;
  };
  const upload = async value=>page.setInputFiles('#file',{
    name:'fixture.json', mimeType:'application/json', buffer:Buffer.from(JSON.stringify(value))
  });
  const width = page.viewportSize().width;
  const reduced = await page.evaluate(()=>matchMedia('(prefers-reduced-motion:reduce)').matches);
  assert.equal(await text('#name'),'Double Orbit');
  assert.equal(await page.locator('#toggle').getAttribute('aria-label'),(reduced?'Play':'Pause')+' preview');
  if(!reduced) await click('#toggle');
  const value=await page.locator('#scrubber').inputValue();
  await page.waitForTimeout(100);
  assert.equal(await page.locator('#scrubber').inputValue(),value);
  await click('#toggle');
  await page.waitForFunction(before=>document.querySelector('#scrubber').value!==before,value);
  await click('#toggle');
  await slider('#scrubber',553);
  assert.equal(await text('#time'),'6.6 s');
  assert.equal(await page.locator('#chips label').count(),6);
  await page.locator('#pan').press('ArrowRight');
  assert.equal(await page.locator('#pan').getAttribute('aria-valuenow'),'14');
  await page.locator('#pan').press('Home');
  await click('#big');
  assert(await page.locator('body.show').count());
  assert(await page.locator('#edit').evaluate(el=>el.inert));
  await page.keyboard.press('Escape');
  assert.equal(await page.locator('body.show').count(),0);
  for (const shape of ['Halo','Strip','Loop']) {
    await click('[data-form="'+shape+'"]');
    assert.equal(await page.locator('#forms button[aria-pressed=true]').getAttribute('data-form'),shape);
    const error=await page.evaluate(()=>document.querySelector('#strip').getContext('webgl2')?.getError()||0);
    assert.equal(error,0);
  }
  for(const [effect,expected] of Object.entries(hashes)) {
    await click('[data-effect="'+effect+'"]');
    assert.equal(await text('#effect'),effect);
    if(width===1440 || effect==='orbit') {
      const data=await download('#frames');
      assert.equal(data.design.effect,effect);
      assert.equal(data.frames.length,240);
      assert(data.frames.every(row=>row.length===360));
      assert.equal(createHash('sha256').update(data.frames.join('')).digest('hex'),expected,effect+' export mismatch');
    }
  }
  for(const name of ['Lagoon','Spectrum','Sundown','Boiler Gold','Nebula','Double Orbit']) {
    await click('[data-name="'+name+'"]');
    assert.equal(await text('#name'),name);
  }
  await slider('#brightness',31);
  await slider('#seconds',1);
  await slider('#chips input:first-of-type >> nth=0','#183ABC');
  const saved=await download('#save');
  assert.equal(saved.colors[0],'#183abc');
  assert.equal(saved.brightness,31);
  assert.equal(saved.seconds,1);
  assert.equal(saved.effect,'mirror');
  await upload({colors:['invalid'],brightness:31,seconds:1});
  await page.waitForSelector('#err:not(:empty)');
  assert.deepEqual(await page.evaluate(()=>palette()),saved);
  const wide={colors:Array(32).fill('#abcdef'),brightness:5,seconds:8,effect:'chase'};
  await upload({design:wide});
  await page.waitForSelector('#chips label:nth-child(32)');
  assert.deepEqual(await page.evaluate(()=>palette()),wide);
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await upload({colors:['#abcdef'],brightness:35,seconds:1});
  await page.waitForFunction(()=>document.querySelectorAll('#chips label').length===1);
  assert.equal(await text('#effect'),'wash');
  assert.equal(await page.locator('#imported').count(),1);
  if(width<=680) {
    await page.evaluate(()=>document.querySelector('#effects').scrollIntoView({block:'center'}));
    const [bar,control] = await Promise.all(['.player','#effects'].map(s=>page.locator(s).boundingBox()));
    assert(bar.y>=0 && bar.y+bar.height<control.y,'Player overlaps editor');
  }
}
module.exports=check;
async function run(){
  const browser=await require('playwright').chromium.launch({headless:true});
  try {
    for(const width of [320,390,768,1440]) {
      const page=await browser.newPage({viewport:{width,height:825},reducedMotion:width===1440?'no-preference':'reduce'});
      const errors = [];
      page.on('pageerror',e=>errors.push(e.message));
      page.on('requestfailed',r=>errors.push(r.url()));
      page.on('request',r=>{if(!/^(file|blob):/.test(r.url()))errors.push(r.url())});
      if(width===320) await page.addInitScript(()=>{
        const original=HTMLCanvasElement.prototype.getContext;
        HTMLCanvasElement.prototype.getContext=function(type,...args) {
          return type==='webgl2'?null:original.call(this,type,...args);
        };
      });
      await page.goto(pathToFileURL(resolve(__dirname, '../docs/index.html')).href);
      await page.evaluate(()=>document.fonts.ready);
      await check(page);
      assert.deepEqual(errors,[]);
      await page.close();
      console.log('Passed',width);
    }
  } finally { await browser.close(); }
}
if(require.main===module)run().catch(error=>{console.error(error);process.exitCode=1});
