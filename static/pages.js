const pageIcons={calculator:'＋',monitor:'▣','book-open':'▤',brain:'◉',globe:'◎',landmark:'⌂',newspaper:'▥'};
const fallbackPageSubjects=[
{name:'Mathematics',slug:'mathematics',description:'Quantitative aptitude and mathematics',icon:'calculator'},
{name:'Computer',slug:'computer',description:'Computer awareness and fundamentals',icon:'monitor'},
{name:'English',slug:'english',description:'English grammar, vocabulary and comprehension',icon:'book-open'},
{name:'Reasoning',slug:'reasoning',description:'Verbal and non-verbal reasoning',icon:'brain'},
{name:'General Knowledge',slug:'gk',description:'Static general knowledge',icon:'globe'},
{name:'General Studies',slug:'gs',description:'History, geography, polity and science',icon:'landmark'},
{name:'Current Affairs',slug:'current-affairs',description:'Daily and monthly exam updates',icon:'newspaper'},
{name:'Hindi',slug:'hindi',description:'Hindi grammar, vocabulary and comprehension',icon:'languages'}];
function safeText(v){return String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
async function getJSON(url){const r=await fetch(url);if(!r.ok)throw new Error('Request failed');return r.json();}
function subjectCard(s){return `<a class="page-card" href="/subjects/${encodeURIComponent(s.slug)}"><img class="page-subject-art" src="/static/images/subjects/${encodeURIComponent(String(s.slug||'').toLowerCase())}.jpg" alt="${safeText(s.name)} illustration" loading="lazy"><h3>${safeText(s.name)}</h3><p>${safeText(s.description||'Explore study chapters and topics.')}</p><small>${s.chapter_count||0} chapters · Explore →</small></a>`;}
async function loadPageSubjects(target){let data=fallbackPageSubjects;try{data=await getJSON('/api/subjects')}catch(e){}const el=document.getElementById(target);if(el)el.innerHTML=data.map(subjectCard).join('');}
async function loadSubjectPage(){const slug=decodeURIComponent(location.pathname.split('/').filter(Boolean).pop()||'');try{const data=await getJSON('/api/subjects/'+encodeURIComponent(slug));document.title=data.subject.name+' | KoupLab';document.getElementById('subjectTitle').textContent=data.subject.name;document.getElementById('crumbSubject').textContent=data.subject.name;document.getElementById('subjectDescription').textContent=data.subject.description||'Explore chapters and topic-wise study material.';const hero=document.getElementById('subjectDescription');if(hero&&!document.getElementById('subjectHeroArt')){const art=document.createElement('img');art.id='subjectHeroArt';art.className='subject-hero-art';art.src='/static/images/subjects/'+encodeURIComponent(String(data.subject.slug||'').toLowerCase())+'.jpg';art.alt=data.subject.name+' illustration';hero.insertAdjacentElement('afterend',art);}const list=document.getElementById('chapterList');if(!data.chapters.length){list.innerHTML='<div class="empty-state">Chapters for this subject will be added soon.</div>';return;}list.innerHTML=data.chapters.map((ch,i)=>`<section class="chapter-block"><div class="chapter-title">Chapter ${i+1}: ${safeText(ch.title)}</div><ul class="topic-links">${(ch.topics||[]).map(t=>`<li><a href="/topics/${t.id}"><span>${safeText(t.title)}</span><span>Open topic →</span></a></li>`).join('')||'<li class="muted">Topics will be added soon.</li>'}</ul></section>`).join('');}catch(e){document.getElementById('subjectTitle').textContent='Subject not found';document.getElementById('chapterList').innerHTML='<div class="empty-state">This subject could not be loaded. <a href="/study">Return to Study Material</a>.</div>';}}
function youtubeEmbed(url){try{const u=new URL(url);let id='';if(u.hostname.includes('youtu.be'))id=u.pathname.split('/').filter(Boolean)[0]||'';else if(u.hostname.includes('youtube.com')){id=u.searchParams.get('v')||u.pathname.split('/').filter(Boolean).pop()||'';if(u.pathname.startsWith('/shorts/'))id=u.pathname.split('/')[2]||'';}return /^[A-Za-z0-9_-]{6,20}$/.test(id)?'https://www.youtube-nocookie.com/embed/'+id:'';}catch(e){return '';}}
async function loadTopicPage(){
 const id=location.pathname.split('/').filter(Boolean).pop(),area=document.getElementById('topicActions');
 try{
  const t=await getJSON('/api/topics/'+encodeURIComponent(id));
  document.title=t.title+' | KoupLab';
  document.getElementById('topicTitle').textContent=t.title;
  document.getElementById('topicMeta').textContent=`${t.subject_name} · ${t.chapter_title}`;
  fetch('/api/student/progress',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({topic_id:Number(id)})}).catch(()=>{});
  document.getElementById('topicSubjectLink').textContent=t.subject_name;
  document.getElementById('topicSubjectLink').href='/subjects/'+encodeURIComponent(t.subject_slug);
  document.getElementById('backToSubject').href='/subjects/'+encodeURIComponent(t.subject_slug);
  area.innerHTML='';
  let count=0;
  const addLink=(label,href,primary=false)=>{if(!href)return;const a=document.createElement('a');a.className='studio-btn'+(primary?' primary':'');a.href=href;a.textContent=label;if(/^https?:/i.test(href)){a.target='_blank';a.rel='noopener noreferrer';}return a;};
  (t.materials||[]).forEach((n,index)=>{
   count++;
   const card=document.createElement('article');card.className='studio-material';
   const h=document.createElement('h2');h.textContent=(index+1)+'. '+(n.title||'Lesson notes');card.appendChild(h);
   if(n.content){const body=document.createElement('div');body.className='studio-note';body.textContent=n.content;card.appendChild(body);}
   const actions=document.createElement('div');actions.className='studio-actions';
   if(n.pdf_url){actions.appendChild(addLink('↗ View PDF',n.pdf_url,true));actions.appendChild(addLink('↓ Download notes',n.pdf_download_url||n.pdf_url+'?download=true'));}
   if(n.youtube_url){actions.appendChild(addLink('▶ Open video lesson',n.youtube_url));}
   if(actions.childElementCount)card.appendChild(actions);
   const embed=youtubeEmbed(n.youtube_url||'');
   if(embed){const wrap=document.createElement('div');wrap.className='studio-video';const frame=document.createElement('iframe');frame.src=embed;frame.title='Video lesson: '+(n.title||t.title);frame.loading='lazy';frame.allow='accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share';frame.allowFullscreen=true;wrap.appendChild(frame);card.appendChild(wrap);}
   area.appendChild(card);
  });
  if(t.notes_url){count++;const card=document.createElement('article');card.className='studio-material';const h=document.createElement('h2');h.textContent='Additional learning resource';card.appendChild(h);const p=document.createElement('p');p.className='studio-note';p.textContent='Open the additional notes prepared for this topic.';card.appendChild(p);const actions=document.createElement('div');actions.className='studio-actions';actions.appendChild(addLink('Open external notes ↗',t.notes_url,true));card.appendChild(actions);area.appendChild(card);}
  if(!count){area.innerHTML='<div class="studio-empty"><b>Lesson coming soon</b><p>This topic is part of the KoupLab study library. Learning notes and video lessons will appear here when published by the KoupLab team.</p></div>';}
  document.getElementById('topicIntro').textContent=count?`${count} learning resource${count===1?'':'s'} available · Study at your own pace.`:'Start with the learning steps above. Resources for this topic will be added soon.';
 }catch(e){document.getElementById('topicTitle').textContent='Topic not found';document.getElementById('topicIntro').textContent='This topic could not be loaded. Return to Study Material.';area.innerHTML='<div class="studio-empty">We could not load this lesson. <a href="/study">Return to Study Material</a>.</div>';}
}
async function loadAllNews(){
 const el=document.getElementById('allNews'); if(!el)return;
 const empty=`<div class="ca-empty-hero"><div class="ca-empty-icon">✦</div><div><span class="eyebrow">COMING TO YOUR DAILY ROUTINE</span><h3>Your daily dose of knowledge is on its way.</h3><p>Fresh headlines and exam-focused current affairs will appear here when published by the KoupLab team.</p></div></div><div class="ca-category-grid"><article class="ca-category-card"><span class="ca-category-icon">🇮🇳</span><div><b>National</b><small>India's important developments</small></div><span class="ca-card-arrow">↗</span></article><article class="ca-category-card"><span class="ca-category-icon">🌍</span><div><b>International</b><small>World events and organizations</small></div><span class="ca-card-arrow">↗</span></article><article class="ca-category-card"><span class="ca-category-icon">₹</span><div><b>Economy</b><small>Banking, finance and business</small></div><span class="ca-card-arrow">↗</span></article><article class="ca-category-card"><span class="ca-category-icon">🔬</span><div><b>Science &amp; Technology</b><small>Discoveries and innovation</small></div><span class="ca-card-arrow">↗</span></article><article class="ca-category-card"><span class="ca-category-icon">🏅</span><div><b>Sports</b><small>Tournaments and achievements</small></div><span class="ca-card-arrow">↗</span></article><article class="ca-category-card"><span class="ca-category-icon">🏛️</span><div><b>Appointments</b><small>Important people and positions</small></div><span class="ca-card-arrow">↗</span></article></div>`;
 try{
  const items=await getJSON('/api/news');
  if(!items.length){el.innerHTML=empty;return;}
  el.innerHTML=`<div class="ca-news-feed">${items.map((n,i)=>`<article class="news-item ca-news-card"><div class="ca-news-symbol">${['✦','◈','◎','▣'][i%4]}</div><div class="ca-news-content"><div class="ca-news-meta"><span class="news-date">${safeText(n.category||'UPDATE')}</span><span class="ca-reading-label">KoupLab Briefing</span></div><h3>${safeText(n.title)}</h3><p>${safeText(n.summary||'')}</p>${n.source_url?`<a class="text-link" href="${safeText(n.source_url)}" target="_blank" rel="noopener">Read source →</a>`:''}</div></article>`).join('')}</div>`;
 }catch(e){el.innerHTML=empty;}
}
document.addEventListener('DOMContentLoaded',()=>{const toggle=document.getElementById('menuToggle');if(toggle)toggle.addEventListener('click',()=>document.getElementById('mainNav').classList.toggle('open'));const year=document.getElementById('year');if(year)year.textContent=new Date().getFullYear();if(document.getElementById('studySubjects'))loadPageSubjects('studySubjects');if(document.getElementById('testSubjects'))loadPageSubjects('testSubjects');if(window.KOUPLAB_PAGE==='subject')loadSubjectPage();if(window.KOUPLAB_PAGE==='topic')loadTopicPage();if(window.KOUPLAB_PAGE==='news')loadAllNews();});
