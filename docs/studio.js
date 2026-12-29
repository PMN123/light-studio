'use strict';

const $ = id => document.getElementById(id);
const motion = matchMedia('(prefers-reduced-motion: reduce)');
const stage = lightStage($('pan'));
const pixels = $('pixels').getContext('2d');
const effectIcons = {
  orbit: '<ellipse cx="11" cy="11" rx="8.5" ry="8"/><ellipse cx="21" cy="11" rx="8.5" ry="8"/><circle cx="25" cy="4" r="2" fill="currentColor"/>',
  sparks: '<path d="M12 1c0 7 3 10 10 10-7 0-10 3-10 10 0-7-3-10-10-10 7 0 10-3 10-10zm14 0v6m-3-3h6m-4 10v6m-3-3h6"/>',
  wash: '<path d="M3 6c6-6 10 6 16 0s8-3 10-2M3 12c6-6 10 6 16 0s8-3 10-2M3 18c6-6 10 6 16 0s8-3 10-2"/>',
  chase: '<path d="m4 4 7 7-7 7m10-14 7 7-7 7m9-14 7 7-7 7"/>',
  aurora: '<path d="M2 10v2m4-6v10m4-14v18m4-14v10m4-7v4m4-6v8m4-12v16m4-10v4"/>',
  comet: '<circle cx="23" cy="11" r="6.5"/><path d="M2 11h11M8 6h6M8 16h6"/>',
  mirror: '<path d="M16 2v18M3 3l9 8-9 8M29 3l-9 8 9 8"/>'
};
const explanations = {
  orbit: 'Two light fronts pass through each other at the center.',
  sparks: 'Individual pixels flicker along a moving band of light.',
  wash: 'The whole strip holds one color at a time.',
  chase: 'A continuous gradient moves from one end to the other.',
  aurora: 'A wave bends the colors as they drift along the strip.',
  comet: 'A bright head pulls a fading tail around the strip.',
  mirror: 'Matching waves move outward from the center.'
};
let drag = null, theta = 0, phi = 0;
let previewVisible = true, sculptureVisible = true, orientation = 0;
let drawingStep = -1;

function palette() {
  return {colors:palettes[chosen].slice(), brightness:Number($('brightness').value),
    seconds:Number($('seconds').value), effect:patterns[chosen]};
}

function paint() {
  const {brightness,seconds} = palette();
  const values = Array.from({length:60},(_,i)=>sample(i/59));
  if (sculptureVisible) stage.paint(values,brightness,orientation);
  const w = pixels.canvas.width / values.length;
  pixels.clearRect(0,0,pixels.canvas.width,pixels.canvas.height);
  values.forEach((value,i) => {
    const color = value.map(v=>Math.round(v*Math.sqrt(brightness/35)));
    pixels.fillStyle='rgb('+color.join(',')+')';
    pixels.fillRect(w*i+1,6,w-2,23);
  });
  const pos = phase/rgb.length;
  $('track').style.setProperty('--progress', (100*pos)+'%');
  $('scrubber').value = Math.round(pos*1000);
  const time = (phase*seconds).toFixed(1)+' s';
  $('time').value = time;
  $('scrubber').setAttribute('aria-valuetext', time + ' of ' + seconds*rgb.length + ' seconds');
  if (drawingStep !== step) {
    drawingStep = step;
    $('step').textContent='Color '+(step+1)+' / '+rgb.length;
    $('hex').textContent = palettes[chosen][step].toUpperCase();
    Array.from($('chips').children).forEach((chip,i) => {
      chip.classList.toggle('active',i===step);
    });
  }
}

function schedule() {
  cancelAnimationFrame(request);
  last = 0;
  if (playing && previewVisible && !document.hidden) request = requestAnimationFrame(animate);
}
function animate(now) {
  if (!playing || !previewVisible || document.hidden) return;
  if (now-last>=1000/48) {
    const delta = last ? Math.min(now-last,200) : 0;
    last = now;
    phase = (phase + delta/(1000*Number($('seconds').value))) % rgb.length;
    if (!motion.matches && !drag) orientation += delta*.00068;
    step = Math.floor(phase);
    paint();
  }
  request = requestAnimationFrame(animate);
}
function playback(active) {
  playing = active;
  const label = active ? 'Pause' : 'Play';
  $('toggle').setAttribute('aria-label',label+' preview');
  $('toggle').title = label + ' preview';
  $('toggle').querySelector('svg').innerHTML = active
    ? '<path stroke-width="3.3" d="M8 5v14m8-14v14"/>'
    : '<path stroke="none" fill="currentColor" d="M7 4v16l13-8z"/>';
  schedule();
}

function updateColor(chip, color) {
  chip.style.backgroundColor=color;
  const channels=[1,3,5].map(i=>parseInt(color.slice(i,i+2),16)/255)
    .map(x=> x<=.04045 ? x/12.92 : ((x+.055)/1.055)**2.4);
  const y=channels[0]*.2126+channels[1]*.7152+channels[2]*.0722;
  chip.style.color = y > .179 ? '#000' : '#fff';
}
function draw() {
  const {colors,brightness,seconds,effect}=palette();
  rgb=colors.map(c=>[1,3,5].map(i=>parseInt(c.slice(i,i+2),16)));
  for (const el of $('effects').children) el.setAttribute('aria-pressed',String(el.dataset.effect===effect));
  $('name').textContent=chosen;
  $('effect').textContent=effect;
  $('compat').textContent=explanations[effect];
  $('duration').textContent=(seconds*colors.length)+' s loop';
  $('secondsLabel').value=seconds+' s';
  $('brightnessLabel').value=brightness+'%';
  for (const name of ['brightness','seconds']) {
    const control=$(name);
    control.style.setProperty('--pct',100*(control.valueAsNumber-control.min)/(control.max-control.min)+'%');
    control.setAttribute('aria-valuetext',$(name+'Label').value);
  }
  Array.from($('chips').children).forEach((chip,i)=>updateColor(chip,colors[i]));
  for (const button of $('presets').children) {
    const label=button.dataset.name;
    button.setAttribute('aria-pressed',String(label===chosen));
    const colors=palettes[label];
    button.querySelector('i').style.background='linear-gradient(135deg,'+
      (colors.length===1?colors.concat(colors):colors).join(',')+')';
  }
  drawingStep=-1;
  paint();
}
function select(name) {
  chosen=name;
  step=phase=0;
  $('chips').style.gridTemplateColumns='repeat('+Math.min(6,palettes[chosen].length)+',minmax(0,1fr))';
  $('chips').replaceChildren();
  palettes[name].forEach((color,i)=>{
    const chip=document.createElement('label'), picker=document.createElement('input'), num=document.createElement('span');
    chip.className='chip';
    num.textContent=String(i+1).padStart(2,'0');
    picker.type='color';
    picker.value=color;
    picker.setAttribute('aria-label','Edit color '+(i+1));
    picker.onclick=()=>{playback(false);phase=step=i;paint();};
    picker.oninput=()=>{playback(false);palettes[name][i]=picker.value.toLowerCase();phase=step=i;draw();};
    chip.append(num,picker);
    $('chips').append(chip);
  });
  draw();
  playback(playing);
}

for(const effect of effectNames){
  const btn=document.createElement('button');
  btn.innerHTML='<svg viewBox="0 0 32 22" aria-hidden="true">'+effectIcons[effect]+'</svg>'+effect[0].toUpperCase()+effect.slice(1);
  btn.dataset.effect=effect;
  btn.onclick=()=>{patterns[chosen]=effect;draw();};
  $('effects').append(btn);
}
function addPreset(name) {
  const btn=document.createElement('button');
  btn.append(document.createElement('i'),name);
  btn.dataset.name=name;
  btn.onclick=()=>select(name);
  if(name==='Imported')btn.id='imported';
  $('presets').append(btn);
}
for(const name of Object.keys(palettes)) addPreset(name);

$('load').onclick=()=>$('file').click();
$('file').onchange=async()=>{
  const file=$('file').files[0];
  if(!file)return;
  $('file').value='';
  $('err').textContent='';
  try{
    if(file.size>2500000)throw Error();
    const payload=JSON.parse(await file.text());
    const {colors,brightness,seconds,effect='wash'}=payload.design||payload;
    if(!Array.isArray(colors)||!colors.length||colors.length>32||
       !colors.every(c=>typeof c==='string'&&/^#[0-9a-f]{6}$/i.test(c))||
       !Number.isInteger(brightness)||brightness<5||brightness>35||
       !Number.isInteger(seconds)||seconds<1||seconds>8||!effectNames.includes(effect))throw Error();
    palettes.Imported=colors.map(c=>c.toLowerCase());
    patterns.Imported=effect;
    if(!$('imported')) addPreset('Imported');
    $('seconds').value=seconds;
    $('brightness').value=brightness;
    select('Imported');
  }catch{
    $('err').textContent='Could not open that design. Choose a valid Light Studio palette JSON file.';
  }
};
$('toggle').onclick=()=>playback(!playing);
$('brightness').oninput=draw;
$('seconds').oninput=()=>{draw();schedule();};
$('scrubber').oninput=e=>{
  playback(false);
  phase=e.target.valueAsNumber/1000*(rgb.length-.000001);
  step=Math.floor(phase);
  paint();
};
$('save').onclick=()=>{
  const link=document.createElement('a');
  link.download='feit-palette.json';
  link.href=URL.createObjectURL(new Blob([JSON.stringify(palette(),null,2)+'\n'],{type:'application/json'}));
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(()=>URL.revokeObjectURL(link.href),3000);
};
function expand() {
  const expanded=document.body.classList.toggle('show');
  $('big').setAttribute('aria-pressed',String(expanded));
  $('big').setAttribute('aria-label',(expanded?'Collapse':'Expand')+' preview');
  $('big').querySelector('path').setAttribute('d',expanded
    ? 'M3 9h6V3m6 0v6h6M3 15h6v6m6 0v-6h6':'M4 10V4h6m4 0h6v6M4 14v6h6m4 0h6v-6');
  for(const element of document.querySelectorAll('header,.panel,footer,.skip'))element.inert=expanded;
  $('big').focus({preventScroll:true});
}
$('big').onclick=expand;
window.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&document.body.classList.contains('show'))expand();
});
function rotate(yaw,pitch){
  theta=Math.max(-Math.PI,Math.min(Math.PI,yaw));
  phi=Math.max(-1.35,Math.min(1.35,pitch));
  stage.orbit(theta,phi);
  $('pan').setAttribute('aria-valuenow',Math.round(theta*180/Math.PI));
  $('pan').setAttribute('aria-valuetext',Math.round(theta*180/Math.PI)+' degrees');
}
for(const button of $('forms').children) {
  button.onclick=()=>{
    const form = button.dataset.form;
    for(const b of $('forms').children)b.setAttribute('aria-pressed',String(b===button));
    stage.setForm(form);
    rotate(0,0);
  };
}
$('pan').addEventListener('pointerdown',e=>{
  if(!e.isPrimary || e.button!==0)return;
  drag={x:e.clientX,y:e.clientY,id:e.pointerId,yaw:theta,pitch:phi};
  $('pan').setPointerCapture(e.pointerId);
});
$('pan').addEventListener('pointermove',e=>{
  if(drag?.id!==e.pointerId)return;
  rotate(drag.yaw+(e.clientX-drag.x)*5/$('pan').clientWidth,
    drag.pitch+(e.clientY-drag.y)*3/$('pan').clientHeight);
});
$('pan').addEventListener('lostpointercapture',()=>{drag=null;});
$('pan').addEventListener('keydown',e=>{
  const directions={ArrowRight:1,ArrowUp:1,ArrowLeft:-1,ArrowDown:-1};
  if(e.key==='Home') rotate(0,0);
  else if(e.key==='End')rotate(Math.PI,0);
  else if(directions[e.key]) rotate(theta+directions[e.key]*.24,phi);
  else return;
  e.preventDefault();
});
motion.addEventListener('change',()=>{if(motion.matches)playback(false);});
document.addEventListener('visibilitychange',schedule);
new IntersectionObserver(([entry])=>{
  previewVisible=entry.isIntersecting;
  schedule();
}).observe(document.querySelector('.stage'));
// Pin only the transport on short screens so the swatches and effects
// can be edited while the sampled strip stays visible.
const preview = document.querySelector('.stage');
new ResizeObserver(() => {
  if (document.body.classList.contains('show')) return;
  const y = document.querySelector('.player').offsetTop;
  preview.style.setProperty('--rack-top', Math.min(0, 10-y) + 'px');
}).observe(preview);
new IntersectionObserver(([entry])=>{
  sculptureVisible = entry.isIntersecting;
  if (sculptureVisible) paint();
}).observe($('pan'));
select(chosen);
