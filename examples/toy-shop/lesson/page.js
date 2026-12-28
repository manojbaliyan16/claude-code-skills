(function(){
const $=id=>document.getElementById(id), prices={tea:120,bread:45};
function show(){ $('out').textContent=''; const card=document.createElement('div'); card.className='react-msg in answer'; card.textContent=$('item').value+': '+prices[$('item').value]; $('out').append(card); }
$('go').addEventListener('click',show);
$('reset').addEventListener('click',()=>{ $('item').value='tea'; show(); });
show();
})();