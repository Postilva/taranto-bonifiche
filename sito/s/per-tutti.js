/* Schede per tutti: contatori dei giorni e pulsante Condividi. */
(function(){
var oggi=new Date();oggi.setHours(0,0,0,0);
function d(s){var p=s.split('-');return new Date(+p[0],p[1]-1,+p[2]);}
function giorni(a,b){return Math.round((b-a)/864e5);}
document.querySelectorAll('[data-dal]').forEach(function(e){
 var a=d(e.dataset.dal),m=(oggi.getFullYear()-a.getFullYear())*12+oggi.getMonth()-a.getMonth();if(oggi.getDate()<a.getDate())m--;
 var y=Math.floor(m/12),r=m%12,n=e.querySelector('.bzn'),t=e.querySelector('.v3sub');
 if(n)n.textContent=y+(y==1?' anno':' anni');
 if(t)t.textContent=(r?('e '+r+(r==1?' mese ':' mesi ')):'')+(e.dataset.coda||'');
});
document.querySelectorAll('[data-scad]').forEach(function(e){
 var g=giorni(d(e.dataset.scad),oggi);
 if(e.dataset.tipo=='late'){e.textContent=g>0?('In ritardo di '+g+(g==1?' giorno':' giorni')):'Risposta attesa entro il '+e.dataset.lbl;}
 else if(e.dataset.tipo=='wait'){e.textContent=g<0?('Risponde entro il '+e.dataset.lbl+' · mancano '+(-g)+(g==-1?' giorno':' giorni')):('In ritardo di '+g+(g==1?' giorno':' giorni'));if(g>0)e.className='st late';}
});
var b=document.querySelector('.v3share button');
if(b)b.onclick=function(){var u=location.href,t=b.dataset.t;if(navigator.share)navigator.share({title:document.title,text:t,url:u}).catch(function(){});else if(navigator.clipboard)navigator.clipboard.writeText(t+' '+u).then(function(){b.textContent='Link copiato';});};
})();
