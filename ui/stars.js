/* Seeded spiral density field projected onto an inclined disc. Render once per size. */
(function(){
const canvas=document.getElementById('galaxy');
let last='';
function render(){
 const w=canvas.clientWidth,h=canvas.clientHeight;
 if(!w||!h||last===w+':'+h)return;
 last=w+':'+h;
 const res=Math.min(devicePixelRatio,2);
 canvas.width=w*res;canvas.height=h*res;
 const ctx=canvas.getContext('2d');
 ctx.scale(res,res);
 let seed=77;
 function rand(){seed=(1664525*seed+1013904223)>>>0;return seed/4294967296}
 const normal=()=>rand()+rand()+rand()+rand()-2;
 function glow(x,y,r,c,opacity=1){
   const g=ctx.createRadialGradient(x,y,0,x,y,r);
   g.addColorStop(0,'rgba('+c+','+opacity+')');
   g.addColorStop(.33,'rgba('+c+','+opacity*.32+')');
   g.addColorStop(1,'rgba('+c+',0)');
   ctx.fillStyle=g;ctx.fillRect(x-r,y-r,r*2,r*2);
 }
 ctx.globalCompositeOperation='lighter';
 for(let i=0;i<900;i++){
  const x=rand()*w,y=rand()*h,r=.35+rand()**5*1.15;
  ctx.fillStyle='rgba(155,194,255,'+(.08+rand()**3*.64)+')';ctx.fillRect(x,y,r,r);
  if(i%48===0)glow(x,y,5,'79,167,255',.4)
 }
 ctx.translate(w/2,h*.52);
 const scale=Math.min(w/790,h/295);ctx.scale(scale,scale);
 ctx.rotate(-.215);
 ctx.save();ctx.scale(1,.46);
 glow(0,0,405,'37,71,211',.32);glow(67,-12,286,'51,41,174',.52);
 glow(-100,0,215,'14,119,225',.52);ctx.restore();
 const colors=['80,164,255','100,130,255','124,95,255','92,211,255','188,202,255'];
 for(let i=0;i<46500;i++){
  const radius=rand()**1.32, r=radius*258, arm=i%3;
  const a=arm*2.094+3.1*Math.log(1+radius*4.8)+normal()*(.29+radius*.14);
  const x=Math.cos(a)*r+normal()*9;
  const y=Math.sin(a)*r*.304+normal()*(7+radius*6);
  const f=(1-radius)**1.27;
  const tone=colors[x>28?(rand()<.6?2:1):(rand()<.4?3:0)];
  if(i<1300){glow(x,y,6+rand()*22,tone,.035*f);continue}
  const s=.27+rand()**6*1.15;
  ctx.fillStyle='rgba('+(i%4?tone:colors[4])+','+((.07+rand()*.78)*f)+')';
  ctx.fillRect(x,y,s,s);
  if(i%144===0)glow(x,y,rand()*3+2,tone,f*.72);
 }
 ctx.save();ctx.scale(1,.49);glow(0,0,90,'65,145,255',.9);glow(0,0,48,'131,198,255',.95);
 ctx.scale(1,.2);glow(0,0,122,'145,198,255',.7);ctx.restore();
 glow(0,0,24,'147,193,255',1);glow(0,0,14,'255,251,246',1);
 for(const [x,y] of [[-184,-53],[135,68],[-109,46],[210,-8],[-284,37],[62,-84]]){
  glow(x,y,10,'110,176,255',.65);
  ctx.fillStyle='#d6eeff';ctx.fillRect(x-1,y-1,2,2);
  ctx.fillStyle='#aacbff99';ctx.fillRect(x-4,y-.35,8,.7);ctx.fillRect(x-.35,y-4,.7,8);
 }
}
new ResizeObserver(render).observe(canvas);render();
})();
