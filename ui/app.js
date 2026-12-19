const $=id=>document.getElementById(id)
const labels={wait:'Đang chờ',meta:'Tìm nguồn',down:'Đang tải',up:'Gửi lên Abyss',verify:'Chờ Abyss',ok:'Hoàn tất',error:'Lỗi',cancel:'Đã hủy'}
const active=j=>['meta','down','up','verify'].includes(j.phase)
const bytes=n=>{
 const i=Math.min(4,Math.floor(Math.log2(Math.max(n,1))/10))
 return +(n/1024**i).toFixed(1)+' '+['B','KiB','MiB','GiB','TiB'][i]
}
let pending=false,key=sessionStorage.ponta||'',jobs=[],seq=0
function show(ok){
 $('login').hidden=ok
 for(const id of ['add','logout','panel']) $(id).hidden=!ok
 $('status').textContent=ok?'Trực tuyến':'Chưa kết nối'
 $('status').className=ok?'online':''
}
function draw(){
 $('count').textContent=jobs.filter(j=>j.phase==='ok').length
 $('pending').textContent=jobs.filter(j=>j.phase==='wait').length
 const list=$('list'),f=$('filter').value
 const rows=jobs.filter(j=>f==='all'||j.phase===f||(f==='active'&&active(j)))
 rows.sort((a,b)=>Number(active(b))-Number(active(a)))
 list.replaceChildren()
 if(!rows.length)list.innerHTML='<div class="empty"><span>⇩</span><h3>Chưa có tác vụ</h3><p>Thêm liên kết magnet hoặc đổi bộ lọc để xem tác vụ.</p></div>'
 for(const j of rows){
  const el=document.createElement('article')
  el.innerHTML='<div class="row"><h3></h3><span class="tag"></span></div><progress></progress><div class="row"><span></span></div>'
  el.querySelector('h3').textContent=j.name
  let tag=el.querySelector('.tag')
  tag.textContent=j.stop&&active(j)?'Đang hủy':labels[j.phase]
  tag.classList.add(j.phase)
  const p=el.querySelector('progress'),bar=el.lastElementChild
  if(j.size)p.value=j.done/j.size
  p.hidden=!active(j)
  bar.firstChild.textContent=j.message||(j.size?active(j)?
    (100*p.value).toFixed(1)+'% · '+bytes(j.done)+' / '+bytes(j.size)+' · '+bytes(j.speed)+'/s'+(j.phase==='down'?' · '+j.peers+' peer':''):bytes(j.size):'')
  function button(t,fn){
   const b=document.createElement('button')
   b.textContent=t;b.onclick=fn;bar.append(b)
  }
  if(!j.stop&&['wait','meta','down','up'].includes(j.phase))button('Hủy',()=>request({cancel:j.id}))
  if(j.url){
   const link=document.createElement('a')
   link.href=j.url;link.target='_blank';link.rel='noopener noreferrer';link.textContent='Mở video ↗';bar.append(link)
   button('Sao chép link',async()=>{
    try{await navigator.clipboard.writeText(j.url);$('error').textContent='Đã sao chép liên kết'}
    catch{prompt('Liên kết video',j.url)}
   })
  }
  list.append(el)
 }
}
async function request(data){
 pending=true;const id=++seq
 try{
  const r=await fetch('/jobs',{method:data?'POST':'GET',headers:{Authorization:'Bearer '+key,'Content-Type':'application/json'},body:JSON.stringify(data),signal:AbortSignal.timeout(12000)})
  if(id!==seq)return
  if(r.status===401){key='';sessionStorage.removeItem('ponta');show(false)}
  if(!r.ok)throw Error(({401:'Token sai hoặc đã hết hiệu lực. Dùng UI_TOKEN mới nhất ở ô 4.',400:'Liên kết magnet không hợp lệ',409:'Đã có tác vụ này',429:'Hàng đợi đã đầy'})[r.status]||'Lỗi HTTP '+r.status)
  const result=await r.json()
  sessionStorage.ponta=key
  show(true)
  if(data?.uri)$('uri').value=''
  if(data||$('error').dataset.network)$('error').textContent=''
  delete $('error').dataset.network
  $('disk').textContent=bytes(result.free)
  $('storage').textContent=result.folder?result.platform+' · '+result.folder:''
  jobs=result.jobs;draw()
 }catch(e){
  if(id!==seq)return
  if(e instanceof TypeError||e.name==='TimeoutError'){
   $('status').textContent='Mất kết nối';$('error').dataset.network=1
  }
  $("error").textContent=e.message
 }finally{if(seq===id)pending=false}
}
$('login').onsubmit=e=>{e.preventDefault();key=$('token').value.trim();$('token').value='';$('error').textContent='';request()}
$('logout').onclick=()=>{sessionStorage.removeItem('ponta');location.reload()}
$('add').onsubmit=e=>{e.preventDefault();request({uri:$('uri').value})}
$('filter').onchange=draw
async function poll(){
 if(key&&!pending&&!document.hidden)await request()
 setTimeout(poll,jobs.some(active)?1500:4500)
}
poll()
