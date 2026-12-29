'use strict';
// Keep simulation and export on exactly the same sampling function.
const palettes = {
  'Double Orbit': ['#02d9fb','#006cff','#7855ff','#ff1e8a','#ff6f28','#ffca75'],
  'Boiler Gold': ['#120c20','#392337','#995c0e','#ffb126','#ffe099','#fff7e2'],
  Spectrum: ['#ff0000','#ffff00','#00ff00','#00ffff','#0000ff','#ff00ff'],
  Sundown: ['#ffb238','#ff6327','#f73657','#c33588','#7036ba','#3736a9'],
  Lagoon: ['#075afe','#008bdd','#00c7ce','#10e79f','#42beec','#4759fe'],
  Nebula: ['#753cff','#a03bfd','#e148ce','#f884af','#cb74ff','#606bff']
};
const patterns={'Double Orbit':'orbit','Boiler Gold':'sparks',Spectrum:'wash',Sundown:'mirror',Lagoon:'aurora',Nebula:'comet'};
const effectNames=['orbit','sparks','wash','chase','aurora','comet','mirror'];
let chosen='Double Orbit', step=0, playing=!matchMedia('(prefers-reduced-motion: reduce)').matches;
let phase=0, last=0, request=0, rgb=[];

function mix(a,b,t){return a.map((v,i)=>v*(1-t)+b[i]*t)}
function gradient(p){
  const n=rgb.length, index=((p%n)+n)%n, lo=Math.floor(index);
  return mix(rgb[lo],rgb[(lo+1)%n],index-lo);
}
function sample(x,p=phase){
  const t=p/rgb.length, r=Math.abs(2*x-1);
  const wave=Math.sin(2*Math.PI*(x*1.35-t)), tail=((t*2-x)%1+1)%1;
  switch(patterns[chosen]){
    case 'orbit': {
      const center=0.5+0.43*Math.cos(t*2*Math.PI), other=1-center;
      const a=gradient(1+Math.sin(2*Math.PI*t)), b=gradient(4+Math.cos(2*Math.PI*t));
      const plume=(distance)=>Math.exp(-distance*distance*42)*.7+Math.exp(-distance*distance*900)*.6;
      const left=plume(center-x), right=plume(other-x);
      const flare=0.55*Math.exp(-Math.pow(center-other,2)*30-100*Math.pow(x-.5,2));
      const background=gradient(p+2*x);
      return a.map((v,j)=>Math.min(255,0.10*background[j]+v*left+b[j]*right+255*flare));
    }
    case 'sparks': {
      const ember=.5+.5*Math.cos(2*Math.PI*(2*t-x));
      const zone=Math.min(59,Math.floor(60*x)), seed=(Math.sin(zone*234.5)*314.272)%1;
      const spark=Math.pow(.5+.5*Math.cos(2*Math.PI*(t*(2+zone%4)+seed)),12);
      const trail=Math.pow(ember,5);
      const heat=Math.min(1, .22+.12*ember+.47*trail+spark*(.23+.42*trail));
      return gradient(heat*(rgb.length-1)).map(v=>v*(.4+.6*heat));
    }
    case 'chase': return gradient(x*rgb.length-p);
    case 'aurora': return gradient(p+x*2.3+wave*0.69+0.32*Math.cos(x*13+t*4*Math.PI)).map(v=>v*(0.65+0.3*wave));
    case 'mirror': return gradient(p-r*2.4).map(v=>v*(0.68+0.32*Math.cos(6*r-t*4*Math.PI)));
    case 'comet': {
      const head=Math.max(0,1-Math.min(tail,1-tail)*55);
      return mix(gradient(p-tail*4).map(v=>v*(0.04+0.96*Math.exp(-tail*9))),[255,255,255],head*0.78);
    }
    default: return rgb[Math.floor(p)%rgb.length];
  }
}
