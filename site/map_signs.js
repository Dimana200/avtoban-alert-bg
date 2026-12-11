// Road-sign pictures for the marks on the map: the same as in the app (app assets/map_signs.js, 6.12.2026).
// Loaded before the page draws anything; the app's own copy then finds them in place (__sgOn).
var SG=(function(){
var K='#1A1A1A',R='#D7262E',B='#1E5AA8';
function tri(x){return '<path d="M50 6L95 88Q97 93 91 93H9Q3 93 5 88Z" fill="#fff" stroke="'+R+'" stroke-width="9" stroke-linejoin="round"/>'+x;}
function circ(x){return '<circle cx="50" cy="50" r="44" fill="#fff" stroke="'+R+'" stroke-width="11"/>'+x;}
function blue(x){return '<rect x="5" y="5" width="90" height="90" rx="12" fill="'+B+'" stroke="#fff" stroke-width="5"/>'+x;}
function car(x,y,s,rot,col){return '<g transform="translate('+x+' '+y+') rotate('+(rot||0)+') scale('+s+')"><path d="M-14 2V-3L-9 -4L-5 -10H6L11 -4L14 -3V2Z" fill="'+(col||K)+'"/><circle cx="-8" cy="3" r="3.2" fill="'+(col||K)+'" stroke="#fff" stroke-width="1.2"/><circle cx="8" cy="3" r="3.2" fill="'+(col||K)+'" stroke="#fff" stroke-width="1.2"/></g>';}
var P={
 accident:tri('<g transform="translate(33 72) rotate(-14) scale(1.35)"><path d="M-14 2V-3L-9 -4L-5 -10H4L9 -4L13 -2V2Z" fill="'+K+'"/><circle cx="-8" cy="3" r="3.2" fill="'+K+'" stroke="#fff" stroke-width="1.2"/><circle cx="7" cy="3" r="3.2" fill="'+K+'" stroke="#fff" stroke-width="1.2"/></g><g transform="translate(67 72) rotate(14) scale(-1.35 1.35)"><path d="M-14 2V-3L-9 -4L-5 -10H4L9 -4L13 -2V2Z" fill="'+K+'"/><circle cx="-8" cy="3" r="3.2" fill="'+K+'" stroke="#fff" stroke-width="1.2"/><circle cx="7" cy="3" r="3.2" fill="'+K+'" stroke="#fff" stroke-width="1.2"/></g><path d="M50 36l3 7 7-3-3 7 7 3-7 2 2 7-6-4-3 6-3-6-6 4 2-7-7-2 7-3-3-7 7 3z" fill="'+R+'"/>'),
 closed:'<circle cx="50" cy="50" r="46" fill="'+R+'" stroke="#fff" stroke-width="4"/><rect x="18" y="41" width="64" height="18" fill="#fff"/>',
 roadworks:tri('<circle cx="52" cy="39" r="5.5" fill="'+K+'"/><path d="M48 47L40 63" stroke="'+K+'" stroke-width="8" stroke-linecap="round"/><path d="M40 63L33 71L33 83M40 63L46 72L45 83" stroke="'+K+'" stroke-width="5" fill="none" stroke-linecap="round" stroke-linejoin="round"/><path d="M48 49L53 68" stroke="'+K+'" stroke-width="4.5" stroke-linecap="round"/><path d="M27 50L64 77" stroke="'+K+'" stroke-width="3.2" stroke-linecap="round"/><path d="M61 73L70 75L66 82Z" fill="'+K+'"/><path d="M58 85Q66 70 71 63Q75 59 78 63Q84 74 89 85Z" fill="'+K+'"/>'),
 ice:tri(car(50,52,1.25,0)+'<path d="M38 82c4-6-4-9 0-15M46 82c4-6-4-9 0-15M58 82c-4-6 4-9 0-15M66 82c-4-6 4-9 0-15" stroke="'+K+'" stroke-width="3" fill="none" stroke-linecap="round"/>'),
 fog:tri('<path d="M28 56h44M24 66h52M28 76h44" stroke="#5C6370" stroke-width="5" stroke-linecap="round"/><path d="M35 48a9 9 0 0 1 9-11a11 11 0 0 1 20 3a7 7 0 0 1 1 8z" fill="'+K+'"/>'),
 rain:tri('<path d="M30 58a10 10 0 0 1 10-12a13 13 0 0 1 24 3a8 8 0 0 1 5 9z" fill="'+K+'"/><path d="M36 66l-3 9M46 66l-3 9M56 66l-3 9M66 66l-3 9" stroke="#1C7ED6" stroke-width="4" stroke-linecap="round"/>'),
 wind:tri('<path d="M30 82V34" stroke="'+K+'" stroke-width="4"/><path d="M31 38l40 6v12l-40 6z" fill="'+R+'"/><path d="M45 40v20M58 42v16" stroke="#fff" stroke-width="5"/>'),
 rocks:tri('<path d="M18 88l14-52h10l-6 52z" fill="'+K+'"/><circle cx="55" cy="50" r="6" fill="'+K+'"/><circle cx="64" cy="66" r="5" fill="'+K+'"/><circle cx="54" cy="80" r="6" fill="'+K+'"/>'),
 stranded:tri('<g transform="translate(-4 0)"><path d="M18 78V69L24 67L30 58H46L52 67H66L68 72V78Z" fill="'+K+'"/><path d="M52 67L56 50L61 51L56 68Z" fill="'+K+'"/><path d="M33 61H40V66H29ZM43 61H45L49 66H43Z" fill="#fff"/><circle cx="28" cy="79" r="5" fill="'+K+'" stroke="#fff" stroke-width="2"/><circle cx="59" cy="79" r="5" fill="'+K+'" stroke="#fff" stroke-width="2"/></g><path d="M74 62l9 16H65z" fill="none" stroke="'+R+'" stroke-width="3.5" stroke-linejoin="round"/>'),
 jam:tri(car(50,50,0.95,0)+car(40,66,1,0)+car(60,66,1,0)+car(30,82,1,0)+car(70,82,1,0)),
 narrow:tri('<path d="M36 86V60L44 44V30M64 86V60L56 44V30" stroke="'+K+'" stroke-width="6" fill="none"/>'),
 danger:tri('<rect x="45" y="34" width="10" height="32" rx="3" fill="'+K+'"/><circle cx="50" cy="77" r="6" fill="'+K+'"/>'),
 lights:tri('<rect x="38" y="30" width="24" height="56" rx="6" fill="'+K+'"/><circle cx="50" cy="40" r="6" fill="'+R+'"/><circle cx="50" cy="57" r="6" fill="#F7B500"/><circle cx="50" cy="74" r="6" fill="#2FB344"/>'),
 fixedcam:blue('<rect x="22" y="34" width="46" height="28" rx="5" fill="#fff"/><path d="M68 42l12-7v26l-12-7z" fill="#fff"/><circle cx="40" cy="48" r="8" fill="'+B+'"/><circle cx="40" cy="48" r="4" fill="#fff"/><path d="M45 62v18M33 80h24" stroke="#fff" stroke-width="5"/>'),
 bgtoll:'<rect x="5" y="5" width="90" height="90" rx="12" fill="'+B+'" stroke="#389846" stroke-width="7"/><circle cx="38" cy="27" r="8" fill="#fff"/><rect x="29" y="37" width="18" height="28" rx="4" fill="#fff"/><rect x="29" y="45" width="18" height="5" fill="#389846"/><path d="M33 63v20M43 63v20" stroke="#fff" stroke-width="6" stroke-linecap="round"/><path d="M45 43l17-10l4-6" stroke="#fff" stroke-width="5" fill="none" stroke-linecap="round"/><circle cx="71" cy="20" r="11" fill="#fff"/><circle cx="71" cy="20" r="7" fill="'+R+'"/>',
 camera:blue('<rect x="26" y="20" width="42" height="24" rx="5" fill="#fff"/><path d="M68 27l10-6v22l-10-6z" fill="#fff"/><circle cx="42" cy="32" r="7" fill="'+B+'"/><path d="M47 44v8M47 52L28 84M47 52v32M47 52l19 32" stroke="#fff" stroke-width="4.5" stroke-linecap="round"/>'),
 reverse:blue('<path d="M36 82V30M24 40l12-14 12 14" stroke="#fff" stroke-width="7" fill="none" stroke-linejoin="round"/><path d="M64 18v52M52 60l12 14 12-14" stroke="#fff" stroke-width="7" fill="none" stroke-linejoin="round"/>')
};
function svg(k,v){var x=k==='weight'?circ('<text x="50" y="60" text-anchor="middle" font-family="Arial,Helvetica,sans-serif" font-weight="700" font-size="30" fill="'+K+'">'+v+'t</text>'):k==='limit'?circ('<text x="50" y="63" text-anchor="middle" font-family="Arial,Helvetica,sans-serif" font-weight="700" font-size="'+(String(v).length>2?34:40)+'" fill="'+K+'">'+v+'</text>'):k==='avg'?P.fixedcam+'<rect x="52" y="60" width="38" height="30" rx="6" fill="#fff"/><text x="71" y="83" text-anchor="middle" font-family="Arial" font-weight="700" font-size="24" fill="'+B+'">Ø</text>':P[k]||P.danger;
 return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" width="100%" height="100%">'+x+'</svg>';}
return {svg:svg,keys:Object.keys(P)};})();
function sgIcon(k,v,size,op,title){return L.divIcon({className:'',iconSize:[size,size],iconAnchor:[size/2,size/2],html:'<div title="'+(title||'').replace(/"/g,'')+'" style="width:'+size+'px;height:'+size+'px;opacity:'+(op||1)+'">'+SG.svg(k,v)+'</div>'});}
if(!window.__sgOn&&window.L){window.__sgOn=1;var __od=L.divIcon;
var __RL={'!':'accident','А':'stranded','З':'jam','✕':'closed','Р':'roadworks','М':'fog','В':'wind','Л':'ice','К':'rocks','📷':'camera','C':'fixedcam','Т':'bgtoll','У':'closed'};
L.divIcon=function(o){try{var h=(o&&o.html)||'',k=null,op=1;
if(h.indexOf('#7B2FF7')>0){var m=h.match(/>([^<>]*)<\/div>$/);k=m&&__RL[m[1]];op=h.indexOf('dashed')>0?0.6:1;}
else if(h.indexOf('title="Камера на светофар"')>0)k='lights';
else if(h.indexOf('title="Камера за скорост"')>0)k='fixedcam';
else if(h.indexOf('title="Камера за средна скорост"')>0)k='avg';
if(k){var s=k==='avg'||k==='fixedcam'||k==='lights'?28:32;return __od({className:'',iconSize:[s,s],iconAnchor:[s/2,s/2],html:'<div style="width:'+s+'px;height:'+s+'px;opacity:'+op+'">'+SG.svg(k)+'</div>'});}}catch(e){}return __od(o);};
}
