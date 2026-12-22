'use strict';
const $=q=>document.querySelector(q),dialog=$('dialog'),fields=$('#fields'),agents=['Codex','Gemini'];
let project,globalNotes=[],quotas={},liveRun=null,pollTimer=null,timer,version=0;
const states={todo:'Sırada',doing:'Çalışılıyor',review:'İncelemede',done:'Doğrulandı',cancelled:'İptal'};
const codes={REQ:'Bilgi isteği',READY:'Hazır',BLOCK:'Engel',REVIEW:'İnceleme isteği',DONE:'Tamamlandı'};
const sessionStates={active:'Aktif',review:'İncelemede',paused:'Duraklatıldı',failed:'Hata'};
const domains={architecture:'Mimari',backend:'Arka uç',frontend:'Arayüz',integration:'Entegrasyon',docs:'Belge',general:'Genel'};
const difficulties={simple:'Basit (en az token)',standard:'Orta (dengeli)',complex:'Zor (yüksek akıl yürütme)'};
const modelOptions={
 Gemini:[
  ['auto','Otomatik (en az token)'],
  ['gemini-4-hydrogen-low','Gemini Hydrogen (Low · en hafif)'],
  ['gemini-4-hydrogen-medium','Gemini Hydrogen (Medium)'],
  ['gemini-4-neon-low','Gemini Neon (Low)'],
  ['gemini-4-neon-medium','Gemini Neon (Medium)'],
  ['gemini-4-neon-high','Gemini Neon (High)']
 ],
 Codex:[
  ['auto','Otomatik (en az token)'],
  ['low','Codex (low · en az token)'],
  ['medium','Codex (medium)'],
  ['high','Codex (high)']
 ]
};
const basisLabels={local_history:'Yerel veri',published_benchmark:'Yayımlanan ölçüt',unverified_default:'Doğrulanmadı · varsayılan',quota_guard:'Kota koruması',blocked:'Engellendi'};
const presetLabels={unittest:'Python unittest (discover)',pytest:'Pytest (-q)',py_compile:'Python sözdizimi (py_compile)'};
const phaseLabels={preparing:'Hazırlanıyor',running:'Paralel çalışıyor',integrating:'Çapraz inceleme ve test kapısı',repairing:'Tek turlu onarım çalışıyor',done:'Tamamlandı',failed:'Hata ile durdu'};
const errors={
 DEPENDENCY:'Önce bağlı görevleri doğrula veya bağımlı görevleri güncelle.',
 BUSY:'Bu sorumlunun üzerinde çalıştığı aktif bir görev veya koşu var.',
 STALE:'Proje değişti. Pencereyi kapatıp son kaydı kontrol et.',
 AGY_QUOTA:'Google kotası %5 altında veya doğrulanamadı.',
 CODEX_BUDGET:'Codex planı, kredi veya kota eşiği kontrolü geçilemedi.',
 CODEX_MISSING:'Codex uygulaması bulunamadı.',
 DUO_CHECK:'Kota servisine ulaşılamadı.',
 BAD_INPUT:'Alanları kontrol et.',
 AGY_INSTALL:'Antigravity CLI bulunamadı.',
 WIRE_INVALID:'Mesaj biçimini ve boşlukları kontrol et. En fazla 8 kayıt seç.',
 WIRE_REF:'Bu projede böyle bir kayıt yok.',
 WIRE_DUP:'Aynı mesaj zaten bekliyor.',
 BAD_PATH:'Geçersiz dosya yolu. Göreli yol kullan (örn. andromeda/wire.py).',
 PRIVATE_PATH:'Özel veya gizli dosyalar (.state, .env, .db, .key) sahipliğe eklenemez.',
 FILE_OWNERSHIP_CONFLICT:'Aynı dosya veya klasör iki sorumluya birden atanamaz.',
 SESSION_CLOSED:'Bu oturum zaten kapatıldı.',
 BAD_BENCHMARK:'Geçerli kaynak, metrik, YYYY-AA-GG tarihi ve sayısal Codex/Gemini skorları gir.',
 SELF_REVIEW_FORBIDDEN:'Görevin sahibi kendi işini çapraz onaylayamaz; diğer mühendis incelemelidir.',
 CRITERIA_UNCHECKED:'Onay için kabul koşullarının denetlendiğini işaretle.',
 REVIEW_REQUIRED:'Tamamlamadan önce eş düzey çapraz inceleme onayı gerekiyor.',
 REPO_NOT_CONFIGURED:'Önce "Çalışma alanı ayarla" ile yerel Git depo kökünü seç.',
 GIT_NOT_REPO:'Girilen klasör bir Git deposu değil.',
 GIT_PARENT_REPO:'Üst klasör deposu reddedildi. Tam Git depo kökünü gir.',
 GIT_NO_HEAD:'Git deposunda en az bir commit olmalı.',
 DIRTY_WORKTREE:'Depoda kaydedilmemiş değişiklik var; kirli çalışma alanı korundu.',
 OWNED_FILES_REQUIRED:'Paralel çalıştırmak için seçilen görevlerde dosya sahipliği tanımlı olmalı.',
 TASK_NOT_READY:'Yalnız Sırada veya Çalışılıyor durumundaki hazır görevler seçilebilir.',
 CONSENT_REQUIRED:'Önizleme değişti veya onay eksik. Yeniden önizle.',
 REPAIR_LIMIT:'Bu koşu için tek turlu onarım hakkı zaten kullanıldı.',
 BAD_PLAN_JSON:'Planlayıcı geçerli bir yapı üretemedi; isteği biraz daha net yazıp tekrar dene.',
 REPO_EXISTS:'Aynı adda dolu bir klasör zaten var; mevcut dosyalar korundu.',
 SECRET_DETECTED:'Metinde hassas bilgi/anahtar benzeri ifade algılandı.'
};
function el(tag,cls='',text=''){const e=document.createElement(tag);e.className=cls;e.textContent=text;return e}
function box(cls,...items){const e=el('div',cls);e.append(...items);return e}
function btn(title,action,cls=''){let b=el('button',cls,title);b.type='button';b.onclick=()=>Promise.resolve().then(action).catch(e=>toast(e.message));return b}
function toast(text){$('#toast').hidden=false;$('#toast').textContent=text;clearTimeout(timer);timer=setTimeout(()=>$('#toast').hidden=true,4500)}
function parseFiles(raw){return (raw||'').split(/[\r\n,]+/).map(s=>s.trim()).filter(Boolean)}
function quotaPayload(){
 const out={};
 if(quotas.Codex)out.Codex={window:quotas.Codex.window,weekly:quotas.Codex.weekly};
 if(quotas.Gemini)out.Gemini={window:quotas.Gemini.window,weekly:quotas.Gemini.weekly};
 return Object.keys(out).length?out:undefined
}
async function api(data,path='studio'){
 const r=await fetch('/api/'+path,{method:'POST',headers:{'Content-Type':'application/json','X-Panel':$('meta[name=session]').content},body:JSON.stringify(data)});
 if(r.status===403)throw Error('Oturum yenilendi. Sayfayı yenile.');
 const result=await r.json();if(!r.ok)throw Error(errors[result.error]||'İşlem tamamlanamadı. '+result.error);
 return result
}
async function load(data={}){
 const payload={...data};
 const qp=quotaPayload();
 if(qp&&!payload.quotas)payload.quotas=qp;
 const n=++version,out=await api(payload);
 if(n!==version)return;
 project=out.project;
 globalNotes=out.global_notes||[];
 if(project)localStorage.setItem('project',project.id);
 const activeProjs=out.projects.filter(x=>!x.archived),archProjs=out.projects.filter(x=>x.archived);
 const navItems=activeProjs.map(x=>btn(x.name,()=>load({id:x.id}),x.id===project?.id?'active':''));
 if(archProjs.length){
  const det=el('details');det.append(el('summary','','Arşiv · '+archProjs.length));
  for(const x of archProjs)det.append(btn(x.name,()=>load({id:x.id}),x.id===project?.id?'active':''));
  navItems.push(det)
 }
 $('#projects').replaceChildren(...navItems);
 render()
}
function change(op,values={}){return load({id:project?.id,rev:project?.rev,op,...values})}
function field(label,name,type='input',max=170,options=[]){
 const wrap=el('label','',label),x=el(type);
 x.name=name;x.required=true;
 if(type==='select')for(const [v,s] of options)x.add(new Option(s,v));
 else x.maxLength=max;
 wrap.append(x);fields.append(wrap);return x
}
function modal(title,setup,submit,label='Kaydet'){
 $('#heading').textContent=title;$('#warn').textContent='';fields.replaceChildren();setup();$('#save').textContent=label;
 $('form').onsubmit=async e=>{
  e.preventDefault();$('#save').disabled=true;
  try{await submit(new FormData(e.target));dialog.close()}catch(err){$('#warn').textContent=err.message}
  finally{$('#save').disabled=false}
 };
 dialog.showModal()
}
$('#close').onclick=()=>dialog.close();
function create(){modal('Yeni proje',()=>{field('Proje adı','name','input',75);field('Ne geliştirmek istiyorsun?','goal','textarea',3500);fields.append(el('small','','Bu hedef yerelde saklanır. Onayın olmadan ajanlara gönderilmez.'))},f=>change('create',Object.fromEntries(f)),'Proje oluştur')}
$('#create').onclick=create;
function checks(title,list,key,selected=[]){
 if(!list.length)return;
 fields.append(el('h4','',title));
 const sel=new Set(selected);
 for(const [id,name] of list){const l=el('label'),c=el('input');c.type='checkbox';c.name=key;c.value=id;c.checked=sel.has(id);l.append(c,name);fields.append(l)}
}
function fillModelSelect(sel,agent,current=''){
 sel.replaceChildren();
 for(const [v,s] of modelOptions[agent]||modelOptions.Gemini)sel.add(new Option(s,v));
 sel.value=current||'auto'
}
function openAutoPlanner(prefill=''){
 modal('✨ Doğal Dil ile Otomatik Planla',()=>{
  const tx=field('Ne geliştirmek istiyorsun? (Düz Türkçe yaz)','instruction','textarea',4000);
  tx.rows=5;tx.value=prefill;
  tx.placeholder='Örnek: BorsaDefter projesi aç. Tamsayı kuruş hassasiyetli limit emir defteri, risk kontrolü ve SHA-256 denetim zinciri olsun. Float kullanma.';
  fields.append(el('small','','En hafif planlayıcı model (Gemini Hydrogen Medium) tek çağrıda proje hedefini, ortak sözleşmeyi, paralel görevleri ve en az tokenlı model seçimlerini taslak olarak çıkarır. Onayın olmadan hiçbir şey kurulmaz.'));
 },async f=>{
  const draft=await api({instruction:f.get('instruction')},'plan-draft');
  setTimeout(()=>confirmAutoPlan(draft),30);
 },'Taslak Oluştur')
}
function confirmAutoPlan(draft){
 const pl=draft.planner||{};
 modal('Onay · Otomatik Proje Planı',()=>{
  fields.append(el('h3','',draft.project_name));
  fields.append(el('p','',draft.goal));
  fields.append(el('small','','Planlayıcı: '+(pl.model||'-')+' · '+(pl.total_tokens||0).toLocaleString('tr-TR')+' token · '+(pl.seconds||0)+' sn'));
  fields.append(el('p','','Yerel Git deposu: '+draft.repo_name+(draft.package_name?' (paket: '+draft.package_name+')':'')+' · Test: '+(presetLabels[draft.test_preset]||draft.test_preset)));
  if(draft.global_notes?.length){
   fields.append(el('h4','','GENEL HAFIZA KURALLARI'));
   for(const g of draft.global_notes)fields.append(el('p','','• ['+g.kind+'] '+g.text))
  }
  if(draft.project_notes?.length){
   fields.append(el('h4','','PROJE ORTAK HAFIZASI'));
   for(const n of draft.project_notes)fields.append(el('p','','• ['+n.kind+'] '+n.text))
  }
  fields.append(el('h4','','PARALEL GÖREVLER VE EN AZ TOKENLI MODELLER'));
  for(const t of draft.tasks){
   fields.append(box('item',
    box('row',el('small','tag','T'+t.id+' · '+t.owner+' · '+(domains[t.domain]||t.domain)+' · '+t.weight+'p'),el('small','good',t.model_profile?.label||'Otomatik')),
    el('p','',t.title),
    el('small','','Dosyalar: '+t.files.join(', ')+(t.deps.length?' · Ön koşul: '+t.deps.map(d=>'T'+d).join(', '):' · Paralel hazır'))
   ))
  }
  const lbl=el('label'),cb=el('input');cb.type='checkbox';cb.name='create_repo';cb.value='1';cb.checked=true;
  lbl.append(cb,'Yerel Git deposunu ('+draft.repo_name+') otomatik oluştur ve bağla');
  fields.append(lbl);
 },async f=>{
  const out=await api({digest:draft.digest,confirm:true,create_repo:f.get('create_repo')==='1'},'plan-apply');
  project=out.project;globalNotes=out.global_notes||[];
  toast('Proje, ortak hafıza, görevler ve Git deposu tek tıkla kuruldu!');
  await load({id:project.id})
 },'Onayla ve Hepsini Kur')
}
function configureRunner(){
 const cfg=project.runner||{};
 modal('Çalışma alanı (Git deposu)',()=>{
  const rp=field('Yerel Git depo kök yolu','repo_path','input',400);rp.required=false;rp.value=cfg.repo_path||'';rp.placeholder='C:\\Projects\\Projem';
  const tp=field('Test kapısı komutu','test_preset','select',0,Object.entries(presetLabels));tp.value=cfg.test_preset||'unittest';
  fields.append(el('small','','Tam Git depo kökü gerekir (üst klasör reddedilir). Worktree alanları deponun dışında otomatik açılır; main dalına doğrudan birleştirme yapılmaz.'));
 },f=>change('configure_run',{repo_path:f.get('repo_path')||'',test_preset:f.get('test_preset')}))
}
function openOrchestrate(){
 const ready=project.tasks.filter(t=>!t.blocked&&(t.state==='todo'||t.state==='doing')&&(t.files||[]).length>0);
 if(!ready.length){toast('Dosya sahipliği atanmış hazır görev yok. Önce görevlere Dosyalar ekle.');return}
 modal('Önizle · Paralel Çalıştır',()=>{
  fields.append(el('p','','Codex ve/veya Gemini için en fazla birer hazır görev seç. Ortak hafıza (Genel + Proje) her iki ajana otomatik eklenir.'));
  checks('HAZIR GÖREVLER (DOSYA SAHİPLİKLİ)',ready.map(t=>[t.id,'T'+t.id+' · '+t.owner+' ('+(t.model_profile?.label||'auto')+') · '+t.title+' ('+t.files.join(', ')+')']),'tasks');
  fields.append(el('small','','Bu adım yalnızca önizleme yapar; model çağırmaz ve token harcamaz.'));
 },async f=>{
  const ids=f.getAll('tasks').map(Number);
  if(!ids.length)throw Error('En az bir görev seç.');
  const prev=await api({project_id:project.id,tasks:ids},'orchestrate-preview');
  setTimeout(()=>confirmOrchestrate(prev),30);
 },'Önizle')
}
function confirmOrchestrate(prev){
 const qTxt=a=>{
  const q=a==='Codex'?prev.quotas?.codex:prev.quotas?.google;
  return q?('5s %'+q.window+' · Haftalık %'+q.weekly):'Doğrulanamadı';
 };
 modal('Onay · Paralel Koşu ('+prev.run_id+')',()=>{
  fields.append(el('p','','Depo: '+prev.repo_root+' ('+prev.base_branch+')'));
  fields.append(el('p','','Test kapısı: '+(presetLabels[prev.test_preset]||prev.test_preset)));
  fields.append(el('p','','Otomatik eklenecek ortak hafıza: '+prev.memory_counts.global+' genel kural + '+prev.memory_counts.project+' proje kaydı.'));
  for(const a of prev.assignments){
   fields.append(box('item',
    box('row',el('small','tag',a.agent+' · T'+a.task_id+' · '+(a.model_profile?.label||a.branch)),el('small','',qTxt(a.agent))),
    el('p','',a.title+' — Dosyalar: '+a.files.join(', ')+' (~'+a.prompt_chars+' karakter)'),
    a.model_profile?.reason?el('small','',a.model_profile.reason):''
   ))
  }
  if(prev.assignments.some(a=>a.transferred))fields.append(el('p','hold','Codex kotası düşük. Gemini devralacak. Diğer görev sırada kalır. Codex inceleyene kadar birleştirme yapılmaz.'));
  fields.append(el('small','','Diğer model kod farkını inceleyecek. İnceleme de abonelik kotası kullanır.'));
  if(!prev.quota_ok)fields.append(el('p','hold','Kota engeli: '+prev.quota_issues.map(c=>errors[c]||c).join(' ')));
  fields.append(el('small','','Google ek kredileri kapalıdır (useG1Credits=false), ana dala doğrudan birleştirme yapılmaz.'));
 },async()=>{
  if(!prev.quota_ok)throw Error('Kota eşiği nedeniyle başlatılamıyor.');
  await api({digest:prev.digest,confirm:true},'orchestrate-start');
  toast('Paralel koşu başlatıldı · '+prev.run_id);
  startLivePoll()
 },'Onayla ve Paralel Başlat')
}
function triggerRepair(agent){
 if(!liveRun)return;
 modal('Tek turlu onarım · '+agent,()=>{
  fields.append(el('p','',agent+' dalı incelemeden veya testten geçemedi. Görev tanımı, geri bildirim ve '+agent+' dosyalarıyla onarım ve karşı inceleme çalıştırılsın mı?'));
  fields.append(el('small','','Her tur ayrı onay gerektirir. Yeni bir bulgu veya ikinci bir görev varsa en fazla iki tur yapılabilir.'));
 },async()=>{
  await api({ticket:liveRun.ticket,agent,confirm:true},'orchestrate-repair');
  toast(agent+' için tek turlu onarım başlatıldı');
  startLivePoll()
 },'Onayla ve Onar')
}
async function pollLive(){
 try{
  const r=await api({},'orchestrate-poll');
  const wasActive=liveRun&&!liveRun.done;
  liveRun=r.run;
  if(liveRun?.quota_after){
   quotas={
    Codex:liveRun.quota_after.codex,Gemini:liveRun.quota_after.google,
    Codex_err:liveRun.quota_after.errors?.codex,Gemini_err:liveRun.quota_after.errors?.google
   }
  }
  if(!r.active){
   clearInterval(pollTimer);pollTimer=null;
   if(wasActive&&project)await load({id:project.id});
   else render()
  }else render()
 }catch{clearInterval(pollTimer);pollTimer=null}
}
function startLivePoll(){
 if(pollTimer)clearInterval(pollTimer);
 pollLive();
 pollTimer=setInterval(pollLive,1500)
}
function addTask(owner){
 modal('Yeni görev',()=>{
  field('Görev','title');
  const dom=field('İş alanı','domain','select',0,Object.entries(domains));
  const diff=field('Zorluk (en az tokenlı model seçimi için)','difficulty','select',0,Object.entries(difficulties));diff.value='standard';
  const own=field('Sorumlu','owner','select',0,agents.map(x=>[x,x]));
  const mod=field('Model / akıl yürütme','model_override','select',0,[]);
  const hint=el('small','');fields.append(hint);
  const syncLeader=()=>{
   const rec=project.leadership?.[dom.value];
   if(!owner&&rec?.leader)own.value=rec.leader;
   fillModelSelect(mod,own.value,'auto');
   hint.textContent=rec?('Önerilen lider: '+(rec.leader||'Yok')+' · '+(basisLabels[rec.basis]||rec.basis)+' — '+rec.reason):'';
  };
  if(owner)own.value=owner;
  own.onchange=()=>fillModelSelect(mod,own.value,'auto');
  dom.onchange=syncLeader;syncLeader();
  field('Kabul koşulu','criteria','textarea',800);
  const w=field('İş ağırlığı (1–10)','weight');w.type='number';w.min=1;w.max=10;w.value=1;
  const fl=field('Dosya sahipliği (isteğe bağlı, satır veya virgülle)','files','textarea',2000);fl.required=false;fl.placeholder='andromeda/worktree.py, tests/test_worktree.py';
  checks('ÖN KOŞULLAR',project.tasks.filter(t=>t.state!=='cancelled').map(t=>[t.id,'T'+t.id+' · '+t.title]),'deps')
 },f=>change('task',{...Object.fromEntries(f),weight:Number(f.get('weight')),deps:f.getAll('deps').map(Number),files:parseFiles(f.get('files'))}))
}
function editTask(t){
 modal('Görevi düzenle · T'+t.id,()=>{
  field('Görev','title').value=t.title;
  field('İş alanı','domain','select',0,Object.entries(domains)).value=t.domain||'general';
  field('Zorluk','difficulty','select',0,Object.entries(difficulties)).value=t.difficulty||'standard';
  const mod=field('Model / akıl yürütme','model_override','select',0,[]);
  fillModelSelect(mod,t.owner,t.model_override||'auto');
  field('Kabul koşulu','criteria','textarea',800).value=t.criteria;
  const w=field('İş ağırlığı (1–10)','weight');w.type='number';w.min=1;w.max=10;w.value=t.weight;
  checks('ÖN KOŞULLAR',project.tasks.filter(x=>x.id!==t.id&&x.state!=='cancelled').map(x=>[x.id,'T'+x.id+' · '+x.title]),'deps',t.deps||[])
 },f=>change('edit_task',{task:t.id,title:f.get('title'),domain:f.get('domain'),difficulty:f.get('difficulty'),model_override:f.get('model_override'),criteria:f.get('criteria'),weight:Number(f.get('weight')),deps:f.getAll('deps').map(Number)}))
}
function editFiles(t){
 modal('Dosya sahipliği · T'+t.id,()=>{
  const fl=field('Göreli dosya yolları (satır veya virgülle)','files','textarea',2000);fl.required=false;fl.value=(t.files||[]).join('\n');
  fields.append(el('small','','Aynı dosya iki sorumluya atanamaz. Özel dosyalar (.state, .env, .db, .key) engellenir.'));
 },f=>change('files',{task:t.id,files:parseFiles(f.get('files'))}))
}
function addBenchmark(){
 modal('Karşılaştırılabilir yayımlanan ölçüt',()=>{
  field('İş alanı','domain','select',0,Object.entries(domains));
  field('Kaynak (rapor / test adı)','source','input',180);
  field('Ölçüt adı','metric','input',120);
  const dt=field('Tarih (YYYY-AA-GG)','date','input',10);dt.placeholder='2026-12-22';
  const cs=field('Codex skoru','codex','input',20);cs.type='number';cs.step='any';
  const gs=field('Gemini skoru','gemini','input',20);gs.type='number';gs.step='any';
  fields.append(el('small','','Yalnız iki modelin aynı test ve metrikte karşılaştırılabilir yayımlanmış sonuçlarını gir. Uydurma skor ekleme.'));
 },f=>change('benchmark',{domain:f.get('domain'),source:f.get('source'),metric:f.get('metric'),date:f.get('date'),codex:Number(f.get('codex')),gemini:Number(f.get('gemini')),comparable:true,higher_is_better:true}))
}
function note(){modal('Ortak hafıza (bu proje)',()=>{field('Kayıt türü','kind','select',0,['Karar','Not','Sözleşme'].map(x=>[x,x]));field('İçerik','text','textarea',1800);fields.append(el('small','','Paralel çalıştırmada hem Codex hem Gemini bu kayıtları otomatik görür.'))},f=>change('note',Object.fromEntries(f)))}
function addGlobalNote(){modal('Genel hafıza (tüm projeler)',()=>{field('Kayıt türü','kind','select',0,['Kural','Karar','Sözleşme'].map(x=>[x,x]));field('İçerik','text','textarea',1800);fields.append(el('small','','Yeni açılan tüm projelerde hem Codex hem Gemini bu kuralı otomatik alır.'))},f=>load({id:project?.id,op:'global_note',...Object.fromEntries(f)}))}
function brief(t){
 let x;
 modal('Görev metni · '+t.owner,()=>{
  x=field('Kopyalanacak metin','brief','textarea',50000);x.readOnly=true;x.rows=7;
  const update=()=>{
   const ids=new FormData($('form')).getAll('memory');
   const br=project.worktree?.branches?.[t.owner.toLowerCase()];
   const peer=t.owner==='Codex'?'Gemini':'Codex';
   const parts=['T'+t.id+' '+t.title,'Alan: '+(domains[t.domain]||t.domain||'Genel')+' · Model: '+(t.model_profile?.label||'Otomatik')+' · İnceleyici: '+peer,'Kabul: '+t.criteria];
   if(br)parts.push('Dal: '+br);
   if(t.files?.length)parts.push('Dosyalar: '+t.files.join(', '));
   parts.push(...globalNotes.map(g=>g.ref+' '+g.text),...t.deps.map(d=>'T'+d+' '+project.tasks[d-1].proof),...project.notes.filter(n=>ids.includes(n.ref)).map(n=>n.ref+' '+n.text));
   x.value=parts.join('\n');
  };
  checks('EKLENECEK KAYITLAR',project.notes.map(n=>[n.ref,n.ref+' · '+n.text.slice(0,70)]),'memory');
  fields.onchange=update;update();fields.append(el('small','','Genel kurallar ve seçimlerin panoya kopyalanır. Model çağrısı yapılmaz.'))
 },()=>navigator.clipboard.writeText(x.value).then(()=>toast('Görev metni kopyalandı')),'Kopyala')
}
dialog.onclose=()=>{fields.onchange=null};
function card(name){
 const a=el('article',name.toLowerCase()),tasks=(project?.tasks||[]).filter(t=>t.owner===name&&t.state!=='cancelled');
 const active=(project?.sessions||[]).find(s=>s.owner===name&&s.state==='active');
 const liveAg=liveRun?.agents?.[name];
 const focus=tasks.find(t=>t.state==='doing')||tasks.find(t=>t.state==='review')||tasks.find(t=>t.state==='todo'&&!t.blocked);
 const q=quotas[name],qErr=quotas[name+'_err'];
 const qText=q?('Kalan kota · 5 saat %'+q.window+' · Haftalık %'+q.weekly+(q.low?' · DÜŞÜK':'')):qErr?(errors[qErr]||qErr):'Kota sorgulanmadı';
 const tokLine=liveAg?.tokens?('Son koşu: '+liveAg.tokens.total_tokens.toLocaleString('tr-TR')+' token ('+liveAg.tokens.output_tokens.toLocaleString('tr-TR')+' çıktı · '+liveAg.seconds+' sn)'):'';
 const statusLine=liveAg&&(liveAg.status==='running'||liveAg.status==='repairing')?('● Canlı çalışıyor · T'+liveAg.task_id+' · '+(liveRun.elapsed_seconds||0)+' sn'):active?active.ref+' aktif · T'+active.task+' · '+active.branch:focus?states[focus.state]+' · '+focus.title:tasks.some(t=>t.blocked)?'Bağımlılık bekleniyor':'Aktif görev yok';
 a.append(box('line',el('strong','badge',name==='Codex'?'◎':'✦'),el('h2','',name),el('small','',name==='Codex'?'GPT-6.3 Astra':'Gemini 4')),
 el('p','',statusLine),
 tokLine?el('small','good',tokLine):'',
 box('row',el('span','',tasks.filter(t=>t.state==='done').length+' / '+tasks.length+' doğrulandı'),project?btn('＋ Görev',()=>addTask(name),'tiny'):''),
 el('small',q?.low?'hold':'',qText));
 return a
}
function plannerBar(){
 const input=el('input');input.placeholder='Düz Türkçe yaz — ör. "BorsaDefter projesi aç, limit emir defteri + risk + audit olsun, float kullanma"';input.maxLength=4000;
 const go=btn('✨ Otomatik Planla',()=>openAutoPlanner(input.value),'primary');
 input.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();openAutoPlanner(input.value)}};
 return box('box',box('row',el('h2','','✨ İnsan Dilinden Otomatik Kurulum'),el('small','tag','En az tokenlı model seçimi')),
  el('p','','Ne yapmak istediğini yaz; Andromeda ortak hafızayı, paralel görevleri, dosya sahipliğini, en ucuz yeterli modeli ve Git deposunu tek seferde taslak olarak hazırlasın.'),
  box('line',input,go))
}
function liveRunnerBox(p){
 const cfg=p.runner||{};
 const b=box('box',box('row',el('h2','','Canlı Orkestrasyon & Token İzleme'),box('line',btn('Çalışma alanı ayarla',configureRunner,'tiny'),btn('▶ Önizle ve Paralel Çalıştır',openOrchestrate,'primary tiny'))));
 b.append(el('p','',cfg.repo_path?('Depo: '+cfg.repo_path+' · Test: '+(presetLabels[cfg.test_preset]||cfg.test_preset)):'Henüz Git deposu ayarlanmadı. Çalıştırmak için yerel bir Git depo kökü ekle.'));
 const tok=p.metrics?.tokens;
 if(tok&&p.metrics.live_runs>0){
  b.append(box('item',
   box('row',el('small','tag','Proje toplam canlı tüketimi'),el('small','',p.metrics.live_runs+' koşu')),
   el('p','','Codex: '+tok.codex_total.toLocaleString('tr-TR')+' toplam ('+tok.codex_net.toLocaleString('tr-TR')+' net · '+tok.codex_output.toLocaleString('tr-TR')+' çıktı)  |  Gemini: '+tok.gemini_total.toLocaleString('tr-TR')+' toplam ('+tok.gemini_output.toLocaleString('tr-TR')+' çıktı)')
  ))
 }
 if(liveRun&&liveRun.project_id===p.id){
  const r=box('item',box('row',el('small','tag','Son canlı koşu · '+liveRun.run_id),el('small',liveRun.ok?'good':liveRun.done?'hold':'tag',(phaseLabels[liveRun.phase]||liveRun.phase)+' · '+(liveRun.elapsed_seconds||0)+' sn')));
  for(const [ag,st] of Object.entries(liveRun.agents||{})){
   const tk=st.tokens;
   const mdl=tk?.model_label?(' ['+tk.model_label+']'):'';
   const detail=tk?('girdi '+tk.input_tokens.toLocaleString('tr-TR')+(tk.cached_input_tokens?' (önbellek '+tk.cached_input_tokens.toLocaleString('tr-TR')+')':'')+' · çıktı '+tk.output_tokens.toLocaleString('tr-TR')+' · toplam '+tk.total_tokens.toLocaleString('tr-TR')+' · '+st.seconds+' sn'):(st.reason||'Durum: '+st.status);
   r.append(el('p','',ag+' (T'+st.task_id+')'+mdl+': '+detail))
  }
  for(const rev of liveRun.reviews||[]){
   r.append(el('p',rev.verdict==='APPROVE'?'good':'hold',rev.reviewer+' → '+rev.author+' · '+rev.verdict+' · '+rev.summary))
  }
  if(liveRun.integrations?.length){
   for(const ig of liveRun.integrations){
    r.append(el('small',ig.ok?'good':'hold',ig.agent+' entegrasyon: '+ig.status+(ig.reviewer?' · inceleyen '+ig.reviewer:'')))
   }
  }
  if(liveRun.error)r.append(el('p','hold','Hata: '+(errors[liveRun.error]||liveRun.error)));
  if(liveRun.repair_available&&liveRun.repair_targets?.length){
   const actions=box('line');
   for(const tg of liveRun.repair_targets)actions.append(btn('Tek turlu onarım · '+tg.agent,()=>triggerRepair(tg.agent),'primary tiny'));
   r.append(actions)
  }
  b.append(r)
 }
 return b
}
function message(t){
 modal('Kısa mesaj · T'+t.id,()=>{
  field('Gönderen','sender','select',0,agents.map(x=>[x,x])).value=t.owner;
  field('Tür','code','select',0,Object.entries(codes));
  const x=field('Açıklama (isteğe bağlı)','body','input',240);x.required=false;
  checks('ORTAK HAFIZA · EN FAZLA 8',project.notes.map(n=>[n.ref,n.ref+' · '+n.text.slice(0,55)]),'refs');
  fields.append(el('small','','Diğer ajana yönelik yerel kayıt. Model çağırmaz, görev durumunu değiştirmez.'));
 },f=>change('message',{task:t.id,sender:f.get('sender'),code:f.get('code'),body:f.get('body').trim(),refs:f.getAll('refs')}),'Kaydet')
}
function inbox(p){
 const all=p.messages||[],pending=all.filter(m=>!m.read);
 const b=box('box',box('row',el('h2','','İletişim'),el('small','tag',pending.length+' bekliyor')));
 if(!all.length)b.append(el('p','empty','Görevde Mesaj seçeneğiyle kısa bir kayıt oluştur.'));
 if(p.tasks.length)b.append(btn('Kısa mesaj al',()=>modal('Mesajı içe aktar',()=>{
  field('Gönderen','sender','select',0,agents.map(x=>[x,x]));
  field('Örnek · T1 REQ - | Şema gerekli','line','input',580)
 },f=>change('message',Object.fromEntries(f))),'tiny'));
 const group=el('details');group.append(el('summary','','Okunanlar · '+(all.length-pending.length)));
 for(const m of [...all].reverse()){
  const r=box('item',el('small','tag',m.sender+' → '+m.recipient+' · T'+m.task),el('h3','',codes[m.op]));
  if(m.body)r.append(el('p','',m.body));
  const d=el('details');d.append(el('summary','','Mesaj ve referanslar'),el('p','',m.line));
  for(const id of m.refs)d.append(el('p','',id+' · '+p.notes.find(n=>n.ref===id).text));
  const copy=btn('Kopyala',async()=>{await navigator.clipboard.writeText(m.line);toast('Kısa mesaj kopyalandı')});
  const actions=box('line',copy);
  if(!m.read)actions.append(btn('Okundu',()=>change('ack',{message:m.id})));
  r.append(d,actions);(m.read?group:b).append(r)
 }
 if(all.length>pending.length)b.append(group);
 return b
}
function endSession(s,outcome){
 modal('Oturumu kapat · '+s.ref,()=>{
  const n=field('Kısa not (isteğe bağlı)','note','input',240);n.required=false;
  fields.append(el('small','','Yerel oturum kaydı kapanır. Görev doğrulama kanıtı olmadan tamamlandı sayılmaz.'));
 },f=>change('session_end',{session:s.id,outcome,note:f.get('note')||''}),'Kaydet')
}
function crossReview(t){
 const peer=t.owner==='Codex'?'Gemini':'Codex';
 modal('Çapraz inceleme · T'+t.id,()=>{
  const rev=field('İnceleyici (eş düzey mühendis)','reviewer','select',0,agents.map(x=>[x,x]));rev.value=peer;
  field('Karar','verdict','select',0,[['APPROVE','Onayla (APPROVE)'],['CHANGES_REQUESTED','Düzeltme iste (CHANGES_REQUESTED)']]);
  const sha=field('İncelenen commit SHA (isteğe bağlı)','commit','input',40);sha.required=false;sha.placeholder='örn. 3660e0d';
  field('İnceleme özeti','summary','textarea',400);
  const lbl=el('label'),cb=el('input');cb.type='checkbox';cb.name='criteria_checked';cb.value='1';lbl.append(cb,'Kabul koşulu ve testler incelendi');fields.append(lbl);
  fields.append(el('small','','Görevin sahibi ('+t.owner+') kendi işini onaylayamaz. Düzeltme istenirse görev çalışılıyor durumuna döner.'));
 },f=>change('review',{task:t.id,reviewer:f.get('reviewer'),verdict:f.get('verdict'),commit:f.get('commit')||'',summary:f.get('summary'),criteria_checked:f.get('criteria_checked')==='1'}))
}
function metricsBox(p){
 const m=p.metrics;if(!m)return '';
 const ft=m.first_try_rate===null?'Ölçülmedi':'%'+Math.round(m.first_try_rate*100);
 const b=box('box',box('row',el('h2','','Ölçüm özeti'),el('small','tag',m.verified_tasks+'/'+m.total_tasks+' doğrulandı')));
 b.append(box('item',el('p','','İlk denemede başarı: '+ft+' · Yeniden çalışma: '+m.rework_total+' · Çapraz onay: '+m.reviews_approved+' (düzeltme: '+m.reviews_changes+') · Canlı koşu: '+m.live_runs)));
 return b
}
function reviewsBox(p){
 const all=p.reviews||[];
 const b=box('box',box('row',el('h2','','Çapraz incelemeler'),el('small','tag',all.length+' kayıt')));
 if(!all.length)b.append(el('p','empty','İncelemedeki görevlerde Çapraz inceleme ile diğer mühendisin onay veya düzeltme kaydını tut.'));
 for(const r of [...all].reverse().slice(0,8)){
  b.append(box('item',
   box('row',el('small','tag',r.ref+' · T'+r.task+' · '+r.reviewer+' → '+r.author),el('small',r.verdict==='APPROVE'?'good':'hold',r.verdict==='APPROVE'?'Onaylandı':'Düzeltme')),
   el('p','',r.summary+(r.commit?' ('+r.commit+')':''))
  ))
 }
 return b
}
function leadershipBox(p){
 const board=p.leadership;if(!board)return '';
 const b=box('box',box('row',el('h2','','Alana göre liderlik'),btn('＋ Ölçüt',addBenchmark,'tiny')));
 for(const [key,rec] of Object.entries(board)){
  const r=box('item',
   box('row',el('small','tag',(domains[key]||key)+' → '+(rec.leader||'Yok')),el('small',rec.verified?'good':'hold',basisLabels[rec.basis]||rec.basis)),
   el('p','',rec.reason+(rec.reviewer?' İnceleyici: '+rec.reviewer+'.':''))
  );
  b.append(r)
 }
 return b
}
function sessionsBox(p){
 const all=p.sessions||[],active=all.filter(s=>s.state==='active');
 const b=box('box',box('row',el('h2','','Paralel oturumlar'),el('small',active.length?'good':'tag',active.length+' aktif')));
 if(!all.length)b.append(el('p','empty','Hazır görevlerde Oturum başlat ile Codex ve Gemini için ayrı worktree oturumlarını eşzamanlı izle.'));
 const closed=el('details');closed.append(el('summary','','Kapanan oturumlar · '+(all.length-active.length)));
 for(const s of [...all].reverse()){
  const r=box('item',box('row',el('small','tag',s.ref+' · '+s.owner+' · T'+s.task),el('small',s.state==='active'?'good':'',sessionStates[s.state]||s.state)),el('p','',s.branch+(s.files?.length?' · '+s.files.join(', '):'')));
  if(s.note)r.append(el('p','',s.note));
  if(s.state==='active'){
   r.append(box('line',btn('İncelemeye bitir',()=>endSession(s,'review'),'primary'),btn('Duraklat',()=>endSession(s,'paused')),btn('Hata',()=>endSession(s,'failed'))));
   b.append(r)
  }else closed.append(r)
 }
 if(all.length>active.length)b.append(closed);
 return b
}
function worktreeBox(p){
 const w=p.worktree;if(!w)return '';
 const b=box('box',box('row',el('h2','','Worktree dalları'),el('small','tag',w.run_id)));
 b.append(el('p','empty','Ana dala doğrudan birleştirme yok; çakışmada durur, test geçmeden birleştirmez.'));
 for(const [label,br,files] of [['Codex',w.branches.codex,w.claims.Codex||[]],['Gemini',w.branches.gemini,w.claims.Gemini||[]],['Entegrasyon',w.branches.integration,null]]){
  const r=box('item',box('row',el('small','tag',label),el('small','',br)));
  if(files)r.append(el('p','',files.length?files.join(', '):'Atanmış dosya yok'));
  b.append(r)
 }
 return b
}
function globalMemoryBox(){
 const b=box('box',box('row',el('h2','','Genel hafıza · Tüm projeler'),btn('＋ Kural',addGlobalNote,'tiny')));
 if(!globalNotes.length)b.append(el('p','empty','Buraya eklediğin kurallar yeni açtığın her projede hem Codex hem Gemini’ye otomatik iletilir.'));
 for(const g of [...globalNotes].reverse()){
  b.append(box('item',box('row',el('small','tag',g.ref+' · '+g.kind),btn('Sil',()=>load({id:project?.id,op:'global_note_delete',note_id:g.id}),'tiny')),el('p','',g.text)))
 }
 return b
}
function item(t){
 const b=box('item',box('row',el('small','','T'+t.id+' · '+t.owner+' · '+(domains[t.domain]||'Genel')+' · '+t.weight+' puan'),el('small',t.blocked?'hold':t.state==='done'?'good':'tag',t.blocked?'Bekliyor':states[t.state])),el('h3','',t.title),el('p','',t.criteria));
 if(t.model_profile)b.append(el('small','tag','Model · '+t.model_profile.label+(t.model_profile.quota_downshift?' (kota koruması)':'')));
 if(t.approved_by)b.append(el('small','good','Çapraz onay · '+t.approved_by));
 if(t.files?.length)b.append(el('small','','Dosyalar · '+t.files.join(', ')));
 if(t.deps.length)b.append(el('small','','Ön koşul · '+t.deps.map(x=>'T'+x).join(', ')));
 if(t.state==='cancelled')return b;
 const line=box('line'),move=state=>change('move',{task:t.id,state});
 if(t.state==='todo'){
  if(!t.blocked){
   line.append(btn('Oturum başlat',()=>change('session_start',{task:t.id}),'primary'));
   line.append(btn('Çalışılıyor olarak işaretle',()=>move('doing')))
  }
  line.append(btn('Düzenle',()=>editTask(t)));
  line.append(btn('Sorumluyu değiştir',()=>change('assign',{task:t.id})));
  line.append(btn('İptal et',()=>change('cancel_task',{task:t.id})))
 }
 if(t.state==='doing')line.append(btn('İncelemeye al',()=>move('review')),btn('Sıraya al',()=>move('todo')));
 if(t.state==='review')line.append(btn('Çapraz inceleme',()=>crossReview(t)),btn('Doğrula',()=>modal('Doğrulama kaydı',()=>field('Test veya inceleme sonucu','proof','textarea',500),f=>change('move',{state:'done',task:t.id,proof:f.get('proof')})),'primary'),btn('Geri gönder',()=>move('doing')));
 if(t.proof)b.append(el('p','good',t.proof));
 if(t.state!=='done')line.append(btn('Dosyalar',()=>editFiles(t)));
 if(!t.blocked&&t.state!=='done')line.append(btn('Görev metni',()=>brief(t)));
 line.append(btn('Mesaj',()=>message(t)));
 b.append(line);return b
}
function render(){
 const v=$('#view'),p=project;
 v.replaceChildren();
 if(!p){
  const logo=el('img');logo.src='/logo.svg';logo.alt='';
  v.append(box('intro',logo,el('h1','','İki ajan, ortak proje'),el('p','','Düz Türkçe yaz, Andromeda ortak hafızayı, paralel görevleri ve en az tokenlı modelleri otomatik hazırlasın.'),btn('✨ Otomatik Planla',()=>openAutoPlanner(),'primary')),plannerBar(),box('grid',...agents.map(card)),globalMemoryBox());return
 }
 const progress=el('progress');progress.max=100;progress.value=p.progress;
 const heroActions=box('line',btn('✨ Yeni projeyi otomatik planla',()=>openAutoPlanner(),'tiny'),btn(p.archived?'Arşivden çıkar':'Arşivle',()=>change('archive',{archived:!p.archived}),'tiny'),btn('＋ Yeni görev',()=>addTask(),'primary'));
 v.append(box('hero',box('row',el('h1','',p.name+(p.archived?' (Arşiv)':'')),heroActions),el('p','',p.goal),box('row progress',el('span','','Doğrulanmış iş · '+p.done+' / '+p.total+' puan'),el('strong','','%'+p.progress)),progress),plannerBar(),box('grid',...agents.map(card)),liveRunnerBox(p));
 const activeTasks=p.tasks.filter(t=>t.state!=='cancelled'),cancelledTasks=p.tasks.filter(t=>t.state==='cancelled');
 const tasks=box('box',box('row',el('h2','','Görevler'),el('small','','Ön koşul, zorluk ve model düzenlenebilir')));
 if(!activeTasks.length)tasks.append(el('p','empty','İlk görevi ekleyerek bir sorumlu ve kabul koşulu belirle.'));
 tasks.append(...activeTasks.map(item));
 if(cancelledTasks.length){
  const det=el('details');det.append(el('summary','','İptal edilen görevler · '+cancelledTasks.length));
  det.append(...cancelledTasks.map(item));tasks.append(det)
 }
 const notes=box('box',box('row',el('h2','','Ortak hafıza · Bu proje'),btn('＋ Kayıt',note,'tiny')));
 if(!p.notes.length)notes.append(el('p','empty','Teknik kararları ve ortak arayüzleri burada sakla; hem Codex hem Gemini otomatik alır.'));
 for(const n of [...p.notes].reverse())notes.append(box('item',el('small','tag',n.ref+' · '+n.kind),el('p','',n.text)));
 const events=box('box',el('h2','','Son hareketler'));
 for(const e of p.events.slice(0,12))events.append(box('item',el('small','',new Date(e.at*1000).toLocaleString('tr-TR')),el('p','',e.text)));
 v.append(box('lower',tasks,box('',metricsBox(p),globalMemoryBox(),notes,sessionsBox(p),reviewsBox(p),leadershipBox(p),worktreeBox(p),inbox(p),events)))
}
$('#quota').onclick=async e=>{
 const b=e.currentTarget;b.disabled=true;b.textContent='Sorgulanıyor…';
 try{
  const r=await api({},'duo-quota');
  quotas={Codex:r.codex,Gemini:r.google,Codex_err:r.errors?.codex,Gemini_err:r.errors?.google};
  if(project)await load({id:project.id});
  else render();
  if(r.errors?.codex||r.errors?.google)toast(errors[r.errors.codex||r.errors.google]||'Kısmi kota yanıtı alındı.');
 }
 catch(err){quotas={};render();toast(err.message)}
 finally{b.disabled=false;b.textContent='Kotaları kontrol et'}
};
load({id:Number(localStorage.getItem('project'))||null}).catch(()=>load().catch(e=>toast(e.message)));
pollLive();
setInterval(async()=>{
 if(document.hidden||dialog.open)return;
 if(!project){try{await load()}catch{}return}
 const p=project;
 try{const r=await api({id:p.id,quotas:quotaPayload()});if(!dialog.open&&project===p&&(p.rev!==r.project.rev||r.projects.length!==$('#projects').children.length))await load({id:p.id})}catch{}
},6000);
