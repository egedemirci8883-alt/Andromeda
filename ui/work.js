'use strict';
titles.work='Görev ajanı';
const wModels={auto:'Hibrit seçim',local:'Qwen 4B · yerel',agy:'Antigravity · Gemini Neon',deepfree:'DeepSeek V4.1 Flash 1214 Free · OpenCode',super:'Nemotron Super VL',ultra:'Nemotron Ultra',lightning:'Nemotron Lightning'};
const wTools={auto:'Göreve göre seç',plan:'Görev planı',study:'Çalışma kartları',csv:'CSV analizi',review:'Kod inceleme',python:'Python aracı',tests:'Test taslağı',report:'Rapor ve özet'};
Object.assign(errors,{LOCAL_LENGTH:'Yerel yanıt uzunluk sınırına ulaştı.',LOCAL_SCOPE:'Yerel görevler için rapor ve özet türünde en fazla 2.000 karakter kullan.',LOCAL_REVIEW:'Yerel işlem için ikinci model denetimini kapat. Girdi buluta gönderilmedi.',CODEX_REQUIRED:'Bu iş Codex’e ayrıldı.'});
const wSamples={
 tests:'Yalnızca 1 ile 5 arasında tam sayı alan bir form için sınır değerlerini kapsayan test senaryoları yaz.',
 plan:'Bir haftada kişisel bir web sitesi hazırlamak için uygulama ve test adımlarını planla.',
 study:'Sonlu otomatlar hakkında 5 soru ve cevap hazırla.',
 csv:'Satış tablosunu analiz et. Eksikleri ve ürün sayısı toplamını yorumla.',
 review:'Kodun sınır durumlarını incele ve test öner.',
 python:'Girilen sıcaklığı Celsius’tan Fahrenheit’a dönüştüren bir Python programı yaz.',
 report:'Aşağıdaki notları kısa bir yönetici raporuna dönüştür.'
};
for(const [k,name] of Object.entries(wModels))labels['work-'+k]='Ajan · '+name;
Object.assign(errors,{CSV_INVALID:'Başlığı ve veri satırlarını kontrol et. CSV en çok 24 sütun ve 3.000 kayıt içerebilir.',SOURCE_LENGTH:'Metni 12.000 karaktere kadar kısalt.',SECRET_DETECTED:'Olası bir gizli bilgi bulundu. Anahtarları veya parolaları kaldır.',OUTPUT_INVALID:'Çıktı biçimi doğrulanamadı. Dosya kaydedilmedi.',CONSENT_REQUIRED:'Plan değişti. Görevi yeniden gözden geçir.'});
let wState={text:'',source:'',tool:'auto',model:'auto',check:false};
async function sendToWork(value,origin=null){
 if(running||loading||!value.trim())return toast('Aktarmak için önce bir görev yaz.');
 if((wState.source||wState.text)&&!await confirmBox('Görev değiştirilsin mi?','Önceki taslağın giriş alanları değişecek. Kaydedilmiş çıktılar korunur.','Aktar'))return;
 wState={text:value.length<=2800?value:'',source:value.length>2800?value:'',tool:'auto',model:'auto',check:false,origin};
 setAudience('human');
 go('work')
}
function wSelect(title,values,field){
 const label=el('label','wLabel',title),select=el('select');select.id='w-'+field;
 for(const [key,value] of Object.entries(values))select.add(new Option(value,key));
 select.value=wState[field];select.onchange=()=>{wState[field]=select.value;
 if(field==='tool')$('#w-goal').placeholder=wSamples[select.value]||'Nasıl bir çıktı istiyorsun?'};
 label.append(select);return label
}
function wResult(data){
 const v=$('#view');
 v.replaceChildren(button('Görev ajanı',workPage,'back','back'),el('h2','',data.title),
  el('p','desc',[wModels[data.model],stamp(data.at),data.tokens!=null?fmt(data.tokens)+' token':'Token toplamı bildirilmedi'].join(' · ')));
 if(data.validation)v.append(el('p','desc',data.validation.passed+'/10 doğrulandı · '+data.validation.requests+' istek · '+data.validation.local_fixes+' yerel düzeltme · '+data.validation.repaired+' model düzeltmesi'+(data.issue?' · Eksik satırlar '+Object.keys(data.validation.failed).join(', '):'')));
 else if(data.issue)v.append(el('p','desc','Yerel istatistikler kaydedildi. Model yorumu alınamadı. '+explain(data.issue)));
 else if(data.critic)v.append(el('p','badge '+(data.audit==='done'?'good':'wait'),data.audit==='done'?wModels[data.critic]+' denetimi tamamlandı':'Ana çıktı kaydedildi. Denetim tamamlanamadı. '+explain(data.audit)));
 if(data.files['arac.py'])v.append(el('p','desc','Python sözdizimi kontrol edildi. Kod çalıştırılmadı.'));
 for(const [name,text] of Object.entries(data.files)){
  const box=codebox(name,text,true);if(name.endsWith('.md'))box.classList.add('wrapText');v.append(box)
 }
 const actions=el('div','editBar');
 if(data.origin)actions.append(button('Codex yanıtı hazırla',async()=>{
  try{
   const inbox=await api('inbox');
   if(!inbox.tasks.some(t=>t.id===data.origin))return toast('Görev yanıtlanmış veya süresi dolmuş.');
   const draft=Object.entries(data.files).map(([name,text])=>name+'\n'+text).join('\n\n');
   if(draft.length>12000)return toast('Yanıt çok uzun. İlgili bölümü kopyalayıp görev kutusuna ekle.');
   if(replyDrafts[data.origin]&&!await confirmBox('Taslağı değiştir?','Mevcut yanıt taslağının yerini görev çıktısı alacak.','Değiştir'))return;
   replyDrafts[data.origin]=draft;go('bridge');
   const target=()=>document.querySelector('[data-task="'+data.origin+'"] textarea');
   for(let i=0;i<20&&!target();i++)await delay(100);
   target()?.focus()
  }catch(e){toast(explain(e))}
 },'spark','primary'));
 if(audience==='human')actions.append(button('Yeni görev',()=>{wState={text:'',source:'',tool:'auto',model:'auto',check:false};workPage()},'plus','subtle'));
 v.append(actions);
 v.scrollTop=0;
}
let audience='human';
try{if(localStorage.getItem('workMode')==='codex')audience='codex'}catch{}
function setAudience(id){
 audience=id;
 try{localStorage.setItem('workMode',id)}catch{}
}
for(const [k,name] of Object.entries(wModels))labels['codex-'+k]='Codex · '+name;
function modeHeader(){
 const group=el('div','agentModes');
 group.setAttribute('role','group');group.setAttribute('aria-label','Çalışma modu');
 for(const [id,name,icon] of [['human','İnsan','chat'],['codex','Codex','code']]){
  const item=button(name,()=>{
   setAudience(id);
   workPage()
  },icon);
  item.dataset.audience=id;item.setAttribute('aria-pressed',String(id===audience));group.append(item)
 }
 const line=el('div','editBar modeBar');
 line.append(group,button('Karar defteri',showDecisions,'folder','subtle'));
 $('#view').prepend(line)
}
async function showDecisions(){
 const v=$('#view');
 try{
  const data=await api('decisions');if(page!=='work')return;
  const box=codebox('KARARLAR.txt',data.text,true);box.classList.add('wrapText');
  v.replaceChildren(button('Görev ajanı',workPage,'back','back'),box);v.scrollTop=0
 }catch(e){toast(explain(e))}
}
async function codexPage(){
 heading('Codex görevleri','Codex işi parçalara ayırır ve zorluğu belirler. Andromeda rutin parçaları işler. Son kontrol Codex’te kalır.');
 modeHeader();
 const v=$('#view'),list=el('div','list'),state=el('strong','','Durum okunuyor…');
 const controls=el('div','editBar'),card=el('div','card codexControl'),jobs=el('div','list');
 let accepting,waiting=false,last='';
 const toggle=button('Bekle',()=>update({accepting:!accepting}),'stop','subtle');
 toggle.id='acceptCodex';toggle.disabled=true;
 const probe=button('MCP bağlantısını sına',async()=>{
  probe.disabled=true;probe.textContent='Sınanıyor…';
  try{
   const result=await api('mcp-check');
   probe.textContent='MCP '+result.version+' · Önizleme geçti'
  }catch(e){probe.textContent='Yeniden sına';toast('MCP bağlantısı kurulamadı · '+e.message)}
  finally{probe.disabled=false}
 },'reload','subtle');
 probe.id='probeCodex';
 controls.append(state,probe,toggle);
 const quotas=el('div','list');
 const inspect=button('Kotaları kontrol et',async()=>{
   inspect.disabled=true;quotas.textContent='Plan bilgileri alınıyor…';
   try{
     const r=await api('duo-quota');
     const meter=(name,x)=>row('cube',name,'5 saatlik kotada %'+x.window+' kaldı','Haftalık %'+x.weekly);
     quotas.replaceChildren(meter('Codex',r.codex),meter('Gemini',r.google));
   }catch(e){quotas.textContent=explain(e)}
   finally{inspect.disabled=false}
 },'reload','subtle');
 inspect.id='duoQuota';quotas.id='duoStatus';
 card.append(controls,el('h3','wTitle','Codex + Antigravity'),
   el('p','','Codex tek bir görevle Gemini Neon’dan taslak alır. Google ek kredileri kapalıdır. Kota doğrulanamazsa görev durur. Bu bağlantı NVIDIA kullanmaz.'),
   inspect,quotas,codebox('Codex’e yaz','Paylaşılabilir modülleri andromeda_antigravity ile tek istekte hazırla. Çıktıları yerel testlerle doğrula ve entegrasyonu sen tamamla. Başka sağlayıcı kullanma.'));
 const stats=el('div','wGrid');
 const breakdown=el('div','list'),quality=el('div','list');
 quality.id='moduleQuality';
 list.append(card,el('h3','wTitle','Modül doğrulaması · Tüm zamanlar'),quality,
  el('h3','wTitle','Son 24 saat · Görev dağılımı'),stats,breakdown,
  el('p','desc','Tokenlar tamamlanan işlerde modellerin bildirdiği toplam kullanımdır. Codex kota tasarrufu ölçülmüyor.'),
  el('h3','wTitle','Son çıktılar'),jobs);
 v.append(list);v.scrollTop=0;
 async function update(changes={}){
  if(waiting||!card.isConnected)return;
  waiting=true;
  try{
   const data=await api('codex',changes);if(!card.isConnected)return;
   accepting=data.accepting;
   const active=['NEW','RUNNING','TESTING'].includes(data.latest);
   state.textContent=accepting?'Görev kabulü açık':'Görev kabulü duraklatıldı';
   if(active)state.textContent+=' · İşleniyor';
   else if(['FAILED','BLOCKED','CANCELLED'].includes(data.latest))state.textContent+=' · Son işlem tamamlanamadı';
   card.classList.toggle('accepting',accepting);
   toggle.disabled=false;toggle.replaceChildren(glyph(accepting?'stop':'right'),document.createTextNode(accepting?'Duraklat':'Devam et'));
   const signature=JSON.stringify([data.items,data.metrics,data.quality]);
   if(signature===last)return;
   last=signature;jobs.replaceChildren();
   const q=data.quality;
   const groups=data.items.slice(0,20).filter(x=>x.title.startsWith('Modül grubu · '));
   const planned=groups.reduce((sum,x)=>sum+x.title.split(' · ')[1].split(', ').length,0);
   if(q)quality.replaceChildren(
    row('cube','Gruplu üretim',groups.length+' grupta '+planned+' işlev istendi · Son 20 çıktı',String(planned)),
    row('code','Bileşen kütüphanesi',q.components.join(' · ')||'Kayıt yok',String(q.components.length)),
    row('spark','Testi geçen model çıktıları',q.repaired+' modül yerelde düzeltilip yeniden sınandı',q.passes+' / '+q.attempts));
   const totals=(...kinds)=>data.metrics.filter(r=>kinds.includes(r.outcome)).reduce((n,r)=>n+r.count,0);
   stats.replaceChildren(row('spark','Andromeda','Yeni çıktı',String(totals('done'))),row('reload','Tekrar kullanılan','Önbellek veya ortak istek',String(totals('cache','shared'))),
    row('code','Codex’te kalan','Model çağrısı gerekmedi',String(totals('kept'))),row('back','Geri dönen','Tamamlanamayan işler',String(totals('failed'))));
   breakdown.replaceChildren();
   for(const m of data.metrics.filter(x=>x.outcome==='done')){
    breakdown.append(row('cube',wModels[m.model],m.count+' iş · ortalama '+(m.ms/1000).toFixed(2)+' sn',m.tokens==null?'Bilinmiyor':fmt(m.tokens)+' token'))
   }
   for(const item of data.items){
    const meta=[wModels[item.model],stamp(item.at),item.tokens!=null?fmt(item.tokens)+' token':''].filter(Boolean).join(' · ');
    jobs.append(row('code',item.title,meta,item.issue?'Kısmi':'Aç',async()=>{
     try{const artifact=await api('artifact',{id:item.id});if(card.isConnected)wResult(artifact)}catch(e){toast(explain(e))}
    }))
   }
   if(!data.items.length)jobs.append(el('p','desc','Codex’ten gelen ilk çıktı burada görünecek.'))
  }catch(e){state.textContent='Durum okunamadı';toggle.disabled=true;toast(explain(e))}
  finally{waiting=false}
 }
 async function poll(){
  if(!card.isConnected)return;
  if(!document.hidden)await update();
  if(card.isConnected)setTimeout(poll,4000)
 }
 await poll()
}
async function workPage(){
 if(audience==='codex')return codexPage();
 const v=$('#view');
 heading('Görev ajanı','Hedefini yaz. Andromeda uygun modeli seçip çıktıyı hazırlasın.');
 modeHeader();
 const card=el('div','card editCard workCard'),row1=el('div','wGrid');
 if(wState.origin){
  const origin=el('div','editBar');
  origin.append(el('span','badge','Codex görevi · '+wState.origin.slice(0,6)),button('Bağlantıyı ayır',()=>{delete wState.origin;workPage()},'x','subtle'));
  card.append(origin)
 }
 row1.append(wSelect('Görev türü',wTools,'tool'),wSelect('Model',wModels,'model'));
 const goal=el('textarea');goal.id='w-goal';goal.maxLength=2800;goal.placeholder=wSamples[wState.tool]||'Örneğin, notlarımdan 8 çalışma kartı oluştur.';goal.value=wState.text;goal.oninput=()=>wState.text=goal.value;
 const source=el('textarea');source.id='w-source';source.maxLength=40000;source.placeholder='İsteğe bağlı metin, kod veya CSV…';source.value=wState.source;source.oninput=()=>wState.source=source.value;
 const samples=el('div','wExamples');
 for(const [k,name] of Object.entries(wTools)){
  if(k==='auto')continue;
  samples.append(button(name,()=>{
   if(!goal.value||Object.values(wSamples).includes(goal.value))goal.value=wState.text=wSamples[k];
   $('#w-tool').value=wState.tool=k;goal.focus()
  },null,'subtle'))
 }
 const picker=el('input');picker.type='file';picker.accept='.txt,.md,.csv,.py,.js,.json,.ts,.v,.sv,.html,.css';picker.hidden=true;
 picker.onchange=async()=>{
  const f=picker.files[0];if(!f)return;
  try{
   if(f.size>140000||!/\.(txt|md|csv|py|js|json|ts|v|sv|html|css)$/i.test(f.name)||/^(?:\.|secrets|credentials)/i.test(f.name))throw Error('file');
   const s=new TextDecoder('utf-8',{fatal:true}).decode(await f.arrayBuffer());
   if(!s.trim()||s.includes('\0')||s.length>40000)throw Error('file');
   if(source.value&&!await confirmBox('Metin değiştirilsin mi?','Seçilen dosya giriş alanındaki metnin yerini alacak.','Değiştir'))return;
   source.value=wState.source=s;if(wState.tool==='auto'&&/\.csv$/i.test(f.name))$('#w-tool').value=wState.tool='csv'
  }catch{toast('UTF-8 metin veya CSV dosyası seç. En fazla 40.000 karakter.')}finally{picker.value=''}
 };
 const tools=el('div','editBar'),label=el('label','wCheck'),check=el('input');check.type='checkbox';check.checked=wState.check;check.onchange=()=>wState.check=check.checked;
 label.append(check,document.createTextNode('İkinci modele denetlet (+1 istek)'));
 const freeNote=el('small','','OpenCode Free · İçerik OpenCode’a gider. Ücretsiz erişim geçicidir. Kota dolarsa işlem durur. Özel veri ekleme.');
 const syncFree=()=>{
   const free=['deepfree','agy'].includes(wState.model);
   freeNote.textContent=wState.model==='agy'?'Antigravity · Yalnız Google plan kotası kullanılır. Ek krediler ve ikinci model kapalı. Özel veri ekleme.':'OpenCode Free · İçerik OpenCode’a gider. Kota dolarsa işlem durur. Özel veri ekleme.';
   if(free)check.checked=wState.check=false;
   check.disabled=free;freeNote.hidden=!free;
 };
 row1.querySelector('#w-model').addEventListener('change',syncFree);syncFree();
 tools.append(button('Dosya ekle',()=>picker.click(),'folder','subtle'),label);
 const tail=el('div','editBar'),preview=button('Planı göster',async()=>{
  if(!goal.value.trim()){goal.focus();return toast('Önce bir hedef yaz.')}
  if(running||loading)return;
  const body={...wState};
  try{
   preview.disabled=true;
   const data=await api('preview',body);
   if(page==='work')wPlan(body,data)
  }catch(e){toast(explain(e))}finally{preview.disabled=false}
 },'spark','primary');
 const auto=button('Görevi çalıştır',async()=>{
  if(!goal.value.trim())return toast('Önce bir hedef yaz.');
  if(running||loading)return;
  const body={...wState};
  try{
   auto.disabled=true;
   const data=await api('preview',body);
   if(page==='work'&&auto.isConnected&&JSON.stringify(body)===JSON.stringify(wState))wPlan(body,data,true)
  }catch(e){toast(explain(e))}finally{auto.disabled=false}
 },'spark','primary');
 preview.className='subtle';
 tail.append(preview,auto);
 card.append(el('small','','Hibrit seçimde kısa metin düzeltmeleri yerelde kalır. Diğer rutin görevler ve ekleri NVIDIA’ya gidebilir. CSV için yalnızca başlıklar ve istatistikler gider. Özel veri ekleme. Planı göster seçeneği dışarı veri göndermez.'));
 card.append(row1,freeNote,goal,samples,source,picker,tools,tail);v.append(card);
 const last=el('div','list');v.append(last);v.scrollTop=0;
 try{
  const {list}=await api('artifacts');
  if(list.length)last.append(el('h3','wTitle','Son çıktılar'));
  for(const item of list){
   last.append(row('folder',item.title,wModels[item.model]+' · '+stamp(item.at),'Aç',async()=>{
    try{const data=await api('artifact',{id:item.id});if(page==='work')wResult(data)}catch(e){toast(explain(e))}
   }))
  }
 }catch(e){toast(explain(e))}
}
function wHandoff(body,reason){
 const v=$('#view');
 heading('Codex’e ayrıldı',reason);
 const bar=el('div','editBar');
 bar.append(button('Düzenle',workPage,'back','subtle'),button('Codex için taslak hazırla',async()=>{
  if(transferText&&transferText!==body.text&&!await confirmBox('Taslak değiştirilsin mi?','Önceki aktarım metni değişecek.','Değiştir'))return;
  transferText=body.text;go('bridge')
 },'code','primary'));
 v.append(codebox('Yalnızca görev metni',body.text),el('p','desc','Taslak hazırlamak kota kullanmaz. Ekler aktarılmaz. Codex’e danışmak için sonraki ekranda gönderimi onayla.'),bar);
 v.scrollTop=0
}
function wPlan(body,{plan,digest},start=false){
 if(plan.owner==='codex')return wHandoff(body,plan.reason);
 const local=plan.model==='local',agy=plan.model==='agy',free=agy||plan.model==='deepfree',sendLabel=local?'Yerelde çalıştır':agy?'Antigravity ile çalıştır':free?'OpenCode Free ile çalıştır':'NVIDIA’ya gönder · '+(plan.critic?2:1)+' istek';
 const v=$('#view');
 heading(plan.title,plan.reason+(local?' İçerik bilgisayarında kalır.':agy?' İçerik Google Antigravity’ye gider. Ek kredi kullanımı kapalı.':free?' İçerik OpenCode’a gider. Ücretsiz erişim yoksa işlem durur.':' İçerik NVIDIA’ya gönderilir.'));
 const list=el('div','list');
 list.append(row('cube',wModels[plan.model],free?'Ücretli modele geçiş kapalı':plan.tool==='csv'?'Yerel hesaplama ve model yorumu':'Tek model çağrısı',agy?'Plan kotası':free?'Free':fmt(plan.limit)+' token'));
 list.append(row('folder','Yerel doğrulama ve kayıt',plan.tool==='csv'?'Ham CSV dosyası bilgisayarında kalır. Sütun adları ve özet değerleri gönderilir.':'Çıktı .state/artifacts klasörüne kaydedilir. Kod çalıştırılmaz.',plan.filename));
 if(plan.critic)list.append(row('shield',wModels[plan.critic],'İlk yanıtı ve aynı girdiyi inceler.','1.000 token'));
 v.append(list,codebox(local?'Görev ve veri · Yerel':agy?'Görev ve veri · Antigravity':free?'Görev ve veri · OpenCode Free':'Görev ve veri · NVIDIA',plan.text+(plan.source?'\n\n'+plan.source:'')));
 const bar=el('div','editBar'),back=button('Düzenle',workPage,'back','subtle');
 const cancel=button('Durdur',async()=>{if(active)await api('cancel',{ticket:active}).catch(e=>toast(explain(e)))},'stop','subtle');cancel.hidden=true;
 const sendBtn=button(sendLabel,async()=>{
  if(running||loading)return;
  busy(true);loading=true;back.hidden=true;sendBtn.disabled=true;cancel.hidden=false;
  try{
   const r=await run({...body,kind:'work',profile:plan.model,confirm:plan.model,confirm_critic:plan.critic,digest},
      d=>sendBtn.textContent=(d.stage||'Başlatılıyor')+' · '+Math.floor(d.seconds)+' sn');
   if(r.artifact)wResult(r.artifact);
   else if(r.status==='CANCELLED')toast('Görev iptal edildi.');
   else if(free)list.append(el('p','desc',explain(r.reason||'FREE_CLIENT')+' Başka modele geçilmedi.'));
   else wHandoff(body,explain(r.reason||r.status))
  }catch(e){toast(explain(e))}
  finally{busy(false);loading=false;active=null;back.hidden=false;cancel.hidden=true;sendBtn.disabled=false;sendBtn.textContent=sendLabel;refresh(false)}
 },'up','primary');
 bar.append(back,cancel,sendBtn);v.append(bar);v.scrollTop=0
 if(start&&!free)sendBtn.click()
}
Object.assign(errors,{FREE_LIMIT:'OpenCode ücretsiz kullanım sınırına ulaşıldı.',FREE_PRICE:'Ücretsiz model ve fiyat doğrulanamadı.',FREE_CLIENT:'OpenCode Free yanıt vermedi veya kullanılamıyor.',FREE_REVIEW:'Ücretsiz modda ikinci model kapalı.'});
errors.NVIDIA_503='Seçilen NVIDIA modeli geçici olarak kullanılamıyor. Otomatik seçimle tekrar deneyebilirsin.';
Object.assign(errors,{AGY_INSTALL:'Antigravity CLI 1.6.2 kurulumu doğrulanamadı.',AGY_QUOTA:'Google plan kotası düşük veya doğrulanamadı.',AGY_FAILED:'Antigravity yanıt vermedi. CLI oturumunu kontrol et.',DUO_CHECK:'Plan bilgileri alınamadı.',CODEX_BUDGET:'Codex için kalan kota veya ek kredi kontrolü geçilemedi.'});
if(location.hash==='#work')go('work');
