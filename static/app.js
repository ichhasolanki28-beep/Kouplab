const iconMap={calculator:'＋',monitor:'▣','book-open':'▤',brain:'◉',globe:'◎',landmark:'⌂',newspaper:'▥'};
const fallbackSubjects=[
{name:'Mathematics',slug:'mathematics',description:'Quantitative aptitude and mathematics',icon:'calculator',chapter_count:0},
{name:'Computer',slug:'computer',description:'Computer awareness and fundamentals',icon:'monitor',chapter_count:1},
{name:'English',slug:'english',description:'Grammar, vocabulary and comprehension',icon:'book-open',chapter_count:0},
{name:'Reasoning',slug:'reasoning',description:'Verbal and non-verbal reasoning',icon:'brain',chapter_count:0},
{name:'General Knowledge',slug:'gk',description:'Static general knowledge',icon:'globe',chapter_count:0},
{name:'General Studies',slug:'gs',description:'History, geography, polity and science',icon:'landmark',chapter_count:0},
{name:'Current Affairs',slug:'current-affairs',description:'Daily and monthly exam updates',icon:'newspaper',chapter_count:0},
{name:'Hindi',slug:'hindi',description:'Hindi grammar, vocabulary and comprehension',icon:'languages',chapter_count:0}];
function escapeHtml(v){return String(v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
async function loadSubjects(){let subjects=fallbackSubjects;try{const r=await fetch('/api/subjects');if(r.ok)subjects=await r.json();}catch(e){}const grid=document.getElementById('subjectGrid');if(!grid)return;const count=document.getElementById('subjectCount');if(count)count.textContent=`${subjects.length} SUBJECTS`;grid.innerHTML='';subjects.forEach(s=>{const a=document.createElement('a');a.className='subject-card';a.href='/subjects/'+encodeURIComponent(s.slug);a.innerHTML=`<img class="subject-art" src="/static/images/subjects/${encodeURIComponent(String(s.slug||'').toLowerCase())}.jpg" alt="${escapeHtml(s.name)} illustration" loading="lazy"><b>${escapeHtml(s.name)}</b><small>${s.chapter_count||0} chapters · Explore →</small>`;grid.appendChild(a);});}
async function loadNews(){
 const el=document.getElementById('newsList'); if(!el)return;
 const fallback=`<div class="home-news-empty"><div class="home-news-empty-icon">✦</div><div><span class="eyebrow">YOUR DAILY EXAM BRIEFING</span><h3>Important updates, made easier to revise.</h3><p>Daily headlines and exam-focused current affairs will appear here when published by KoupLab.</p></div></div><div class="home-news-topics"><span>🇮🇳 National</span><span>🌍 International</span><span>₹ Economy</span><span>🔬 Science</span><span>🏅 Sports</span></div>`;
 try{
  const r=await fetch('/api/news'); if(!r.ok){el.innerHTML=fallback;return;}
  const news=await r.json();
  if(!news.length){el.innerHTML=fallback;return;}
  el.innerHTML=`<div class="home-news-feed">${news.slice(0,4).map((n,i)=>`<article class="home-news-item"><span class="home-news-item-icon">${['✦','◈','◎','▣'][i%4]}</span><div class="home-news-item-copy"><div class="home-news-meta"><span class="news-date">${escapeHtml(n.category||'UPDATE')}</span><span>KOUPLAB BRIEFING</span></div><h3>${escapeHtml(n.title)}</h3><p>${escapeHtml(n.summary||'')}</p>${n.source_url?`<a class="text-link" href="${escapeHtml(n.source_url)}" target="_blank" rel="noopener">Read source →</a>`:''}</div></article>`).join('')}</div>`;
 }catch(e){el.innerHTML=fallback;}
}
document.addEventListener('DOMContentLoaded',()=>{const toggle=document.getElementById('menuToggle');if(toggle)toggle.addEventListener('click',()=>document.getElementById('mainNav').classList.toggle('open'));const year=document.getElementById('year');if(year)year.textContent=new Date().getFullYear();loadSubjects();loadNews();const searchButton=document.getElementById('searchButton');if(searchButton)searchButton.addEventListener('click',()=>{const q=document.getElementById('siteSearch').value.trim().toLowerCase();if(!q)return;const match=fallbackSubjects.find(s=>s.name.toLowerCase().includes(q)||s.slug.includes(q));if(match)location.href='/subjects/'+encodeURIComponent(match.slug);else location.href='/study';});const search=document.getElementById('siteSearch');if(search)search.addEventListener('keydown',e=>{if(e.key==='Enter')searchButton.click();});});


// Keep the pill navigation's active state correct on every public page.
document.addEventListener("DOMContentLoaded", () => {
  const path = window.location.pathname.replace(/\/+$/, "") || "/";
  document.querySelectorAll("#mainNav a[data-nav]").forEach((link) => {
    const href = link.getAttribute("href").replace(/\/+$/, "") || "/";
    const active = path === href ||
      (href === "/study" && (path.startsWith("/subjects/") || path.startsWith("/topics/")));
    link.classList.toggle("active", active);
    if (active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
});
