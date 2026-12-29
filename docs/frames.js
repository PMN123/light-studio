'use strict';
$('frames').onclick=()=>{
  const design=palette(),fps=20,count=60;
  const frameCount=design.colors.length*design.seconds*fps;
  const frames=[];
  for(let frame=0;frame<frameCount;frame++){
    const pos=frame/(fps*design.seconds);
    const row=[];
    for(let i=0;i<count;i++){
      const pixel=sample(i/(count-1),pos).map(c=>Math.round(c*design.brightness/100));
      row.push(pixel.map(c=>c.toString(16).padStart(2,'0')).join(''));
    }
    frames.push(row.join(''));
  }
  const data={format:'rgb8-hex',fps,pixels:count,design,frames};
  const a=document.createElement('a');a.download='light-studio-'+design.effect+'-rgb.json';
  a.href=URL.createObjectURL(new Blob([JSON.stringify(data)],{type:'application/json'}));
  document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),3000);
};
