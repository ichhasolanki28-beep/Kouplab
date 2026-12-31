const el=id=>document.getElementById(id);const safe=v=>String(v??'');const pct=v=>`${Number(v||0).toFixed(1)}%`;const date=v=>v?new Date(v.replace(' ','T')+'Z').toLocaleDateString():'—';
function bar(label,value){const n=Math.max(0,Math.min(100,Number(value)||0));return `<div class="bar-row"><span>${safe(label)}</span><div class="track"><div class="fill" style="width:${n}%"></div></div><b>${pct(n)}</b></div>`}
const api=async(url,opts={})=>{const r=await fetch(url,{credentials:'same-origin',headers:{'Content-Type':'application/json',...(opts.headers||{})},...opts});const d=await r.json().catch(()=>({}));if(!r.ok)throw Error(d.detail||'Request failed');return d};
async function loadAnalytics(){const [meR,aR]=await Promise.all([fetch('/api/student/me'),fetch('/api/student/analytics')]);if(meR.status===401||aR.status===401){location.href='/student';return}if(!meR.ok||!aR.ok)throw Error('Could not load student analytics. Please refresh.');const me=await meR.json(),a=await aR.json(),o=a.overall||{};const insightR=await fetch('/api/student/performance-insights',{credentials:'same-origin'});if(!insightR.ok)throw Error('Could not load performance insights. Please refresh.');const insight=await insightR.json();el('readinessIndicator').textContent=insight.summary.completed_tests?`${insight.readiness_indicator}%`:'—';el('insightLevel').textContent=insight.level;el('insightMessage').textContent=insight.message;el('insightBasis').textContent=insight.basis;const renderAreas=(items,empty)=>items.length?items.map(x=>`<div class="topic"><span><b>${safe(x.subject)}</b><br><small class="muted2">${x.tests} completed test(s)</small></span><b>${pct(x.average_percentage)}</b></div>`).join(''):`<div class="empty">${empty}</div>`;el('strengthAreas').innerHTML=renderAreas(insight.strengths,'No strength area identified yet. Complete more tests.');el('focusAreas').innerHTML=renderAreas(insight.focus_areas,'No subject currently falls below 60%. Keep practising.');el('studentName').textContent=me.name||'Student';el('totalTests').textContent=o.total_tests||0;el('average').textContent=pct(o.average_percentage);el('best').textContent=pct(o.best_percentage);el('correct').textContent=o.correct_answers||0;el('subjectBars').innerHTML=a.subjects.length?a.subjects.map(x=>bar(x.subject,x.average_percentage)).join(''):'<div class="empty">Complete a test to see subject-wise performance.</div>';el('weakTopics').innerHTML=a.topics.length?a.topics.map(x=>`<div class="topic"><span><b>${safe(x.topic)}</b><br><small class="muted2">${safe(x.subject)} · ${x.tests} test(s)</small></span><b>${pct(x.average_percentage)}</b></div>`).join(''):'<div class="empty">No topic-level test data yet. Try tests linked to a topic.</div>';el('recentBars').innerHTML=a.recent.length?a.recent.slice().reverse().map(x=>bar(x.title,x.percentage)).join(''):'<div class="empty">Your completed tests will appear here.</div>';el('historyRows').innerHTML=a.recent.length?a.recent.map(x=>`<tr><td>${safe(x.title)}</td><td>${safe(x.subject)}</td><td><b>${pct(x.percentage)}</b></td><td>${date(x.submitted_at)}</td></tr>`).join(''):'<tr><td colspan="4">No completed tests yet.</td></tr>'}
async function loadEngagement(){const d=await api('/api/student/engagement'),g=d.goal,t=d.today;el('studyStreak').textContent=`${d.streak_days} days`;el('activeDays').textContent=`${d.active_days_last_7} active days this week`;el('goalMinutes').value=g.target_minutes;el('goalQuestions').value=g.target_questions;el('goalLessons').value=g.target_lessons;el('goalProgress').textContent=`${t.study_minutes} / ${g.target_minutes} min`;el('goalSummary').textContent=`${t.questions}/${g.target_questions} questions · ${t.lessons}/${g.target_lessons} lessons`;el('goalBars').innerHTML=[bar('Study minutes',Math.min(100,t.study_minutes/g.target_minutes*100)),bar('Questions',Math.min(100,t.questions/g.target_questions*100)),bar('Lessons',Math.min(100,t.lessons/g.target_lessons*100))].join('')}
async function loadRevision(){const d=await api('/api/student/revision'),items=[...d.incorrect_questions.map(x=>({...x,kind:'Incorrect question',revision_id:x.id})),...d.bookmarks.map(x=>({...x,kind:'Bookmarked question'}))];el('revisionList').innerHTML=items.length?items.map(x=>`<div class="revision-row"><b>${safe(x.kind)} · ${safe(x.test_title)}</b><p>${safe(x.question_text)}</p><small class="muted2">Correct answer: ${safe(x.correct_option)} · ${safe(x.explanation||'Review this question and its concept.')}</small>${x.revision_id?`<p><button data-reviewed="${x.revision_id}">Mark as reviewed</button></p>`:''}</div>`).join(''):'<div class="empty">Your revision list is clear. Bookmark questions or complete tests to build it.</div>';el('revisionList').querySelectorAll('[data-reviewed]').forEach(b=>b.onclick=async()=>{await api('/api/student/revision/'+b.dataset.reviewed,{method:'PUT',body:JSON.stringify({status:'reviewed'})});loadRevision()})}
async function loadPractice(){const d=await api('/api/student/smart-practice');el('smartPractice').innerHTML=d.length?d.map(x=>`<div class="topic recommendation-card"><span><b>${safe(x.title)}</b><br><small class="muted2">${safe(x.subject_name)} · ${safe(x.topic_title)} · ${x.question_count} questions · ${x.my_average==null?'Not attempted':pct(x.my_average)}</small><br><small class="recommendation-reason">${safe(x.recommendation_reason||'Recommended practice')}</small></span><span class="recommendation-action"><em class="priority priority-${safe((x.priority||'Medium').toLowerCase())}">${safe(x.priority||'Medium')} priority</em><a class="practice-link" href="/tests">Practise</a></span></div>`).join(''):'<div class="empty">No published practice tests are available yet.</div>'}

async function loadAchievements(){
 const d=await api('/api/student/achievements');
 el('achievementCount').textContent=`${d.earned_count} / ${d.total_count} earned`;
 const card=x=>`<article class="achievement-card"><span class="achievement-icon">${safe(x.icon)}</span><b>${safe(x.title)}</b><small>${safe(x.description)}</small></article>`;
 const locked=x=>`<article class="achievement-card locked"><span class="achievement-icon">🔒</span><b>${safe(x.title)}</b><small>${safe(x.description)}</small></article>`;
 el('earnedAchievements').innerHTML=d.earned.length?d.earned.map(card).join(''):'<div class="empty">Your first badge is waiting. Complete a test to earn it.</div>';
 el('upcomingAchievements').innerHTML=d.upcoming.length?d.upcoming.map(locked).join(''):'<div class="empty">You have earned every available milestone. Excellent work!</div>';
}

el('goalForm').addEventListener('submit',async e=>{e.preventDefault();try{await api('/api/student/engagement/goal',{method:'PUT',body:JSON.stringify({target_minutes:Number(el('goalMinutes').value),target_questions:Number(el('goalQuestions').value),target_lessons:Number(el('goalLessons').value)})});await loadEngagement()}catch(e){el('dashError').textContent=e.message}});
document.querySelectorAll('[data-log]').forEach(b=>b.onclick=async()=>{const type=b.dataset.log,quantity=type==='study_minutes'?15:type==='questions'?10:1;try{await api('/api/student/engagement/activity',{method:'POST',body:JSON.stringify({activity_type:type,quantity})});await loadEngagement()}catch(e){el('dashError').textContent=e.message}});
el('logoutBtn').addEventListener('click',async()=>{await fetch('/api/student/logout',{method:'POST'});location.href='/student'});

async function loadStudentDoubts(){
 const items=await api('/api/student/doubts');
 el('studentDoubts').innerHTML=items.length?items.map(x=>`<article class="doubt-card"><div style="display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap"><b>#${x.id} · ${safe(x.subject)}${x.topic?' / '+safe(x.topic):''}</b><span class="doubt-status">${safe(x.status)}</span></div><p>${safe(x.question)}</p>${x.has_attachment?`<a href="/api/doubts/${x.id}/attachment" target="_blank" rel="noopener">View attached image</a>`:''}${x.answer?`<div class="doubt-answer"><b>Teacher/Admin answer</b><p>${safe(x.answer)}</p></div>`:'<small class="muted2">Waiting for a response.</small>'}<small class="muted2">${safe(x.created_at||'')}</small></article>`).join(''):'<div class="empty">You have not submitted any doubts yet.</div>';
}
el('doubtForm').addEventListener('submit',async e=>{
 e.preventDefault();const msg=el('doubtMessage');msg.textContent='Submitting…';
 try{
  const d=await api('/api/student/doubts',{method:'POST',body:JSON.stringify({subject:el('doubtSubject').value,topic:el('doubtTopic').value,question:el('doubtQuestion').value})});
  const file=el('doubtImage').files[0];
  if(file){const fd=new FormData();fd.append('file',file);const r=await fetch(`/api/student/doubts/${d.id}/attachment`,{method:'POST',body:fd});const result=await r.json().catch(()=>({}));if(!r.ok)throw Error(result.detail||'Doubt saved, but image upload failed.');}
  msg.textContent='Doubt submitted successfully.';el('doubtForm').reset();await loadStudentDoubts();
 }catch(err){msg.textContent=err.message}
});


async function loadStudyPlanner(){
 const d=await api('/api/student/study-planner'),s=d.summary||{},tasks=d.tasks||[];
 el('plannerTotal').textContent=s.total||0;el('plannerCompleted').textContent=s.completed||0;el('plannerPending').textContent=s.pending||0;
 el('plannerTasks').innerHTML=tasks.length?tasks.map(x=>`<article class="planner-task">
  <div style="display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap"><b>${safe(x.task)}</b><span class="planner-priority ${safe(x.priority)}">${safe(x.priority)} priority</span></div>
  <div class="planner-meta"><span>${safe(x.subject)}</span>${x.topic?`<span>· ${safe(x.topic)}</span>`:''}<span>· ${safe(x.study_date)}</span>${x.study_time?`<span>· ${safe(x.study_time)}</span>`:''}<span>· ${safe(x.status)}</span></div>
  ${x.notes?`<p>${safe(x.notes)}</p>`:''}
  <div class="planner-actions">${x.status==='Pending'?`<button data-planner-done="${x.id}">Mark completed</button>`:`<button data-planner-pending="${x.id}">Reopen</button>`}<button data-planner-delete="${x.id}">Delete</button></div>
 </article>`).join(''):'<div class="empty">No study tasks yet. Add your first task above.</div>';
 el('plannerTasks').querySelectorAll('[data-planner-done],[data-planner-pending]').forEach(b=>b.onclick=async()=>{
  const id=b.dataset.plannerDone||b.dataset.plannerPending,status=b.dataset.plannerDone?'Completed':'Pending';
  try{await api('/api/student/study-planner/'+id,{method:'PUT',body:JSON.stringify({status})});await loadStudyPlanner()}catch(e){el('plannerMessage').textContent=e.message}
 });
 el('plannerTasks').querySelectorAll('[data-planner-delete]').forEach(b=>b.onclick=async()=>{
  if(!confirm('Delete this study task?'))return;
  try{await api('/api/student/study-planner/'+b.dataset.plannerDelete,{method:'DELETE'});await loadStudyPlanner()}catch(e){el('plannerMessage').textContent=e.message}
 });
}
el('plannerDate').value=new Date().toISOString().slice(0,10);
el('plannerForm').addEventListener('submit',async e=>{
 e.preventDefault();const msg=el('plannerMessage');msg.textContent='Saving…';
 try{
  await api('/api/student/study-planner',{method:'POST',body:JSON.stringify({subject:el('plannerSubject').value,topic:el('plannerTopic').value,task:el('plannerTask').value,study_date:el('plannerDate').value,study_time:el('plannerTime').value,priority:el('plannerPriority').value,notes:el('plannerNotes').value})});
  el('plannerForm').reset();el('plannerDate').value=new Date().toISOString().slice(0,10);msg.textContent='Study task added.';await loadStudyPlanner();
 }catch(err){msg.textContent=err.message}
});


const htmlSafe=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function loadStudentNotifications(){
 const data=await api('/api/student/notifications'),items=data.notifications||[];
 el('notificationUnread').textContent=data.unread_count||0;
 el('studentNotifications').innerHTML=items.length?items.map(n=>`<article class="notification-item ${n.is_read?'read':''}">
  <span class="notification-dot"></span><div><h3>${htmlSafe(n.title)} <small style="display:inline">${htmlSafe(n.category)}</small></h3>
  <p>${htmlSafe(n.message)}</p><small>${htmlSafe(n.created_at)}</small></div>
  ${n.is_read?'':'<button type="button" data-notification-read="'+n.id+'">Mark read</button>'}
 </article>`).join(''):'<div class="empty">You’re all caught up. New updates will appear here.</div>';
 el('studentNotifications').querySelectorAll('[data-notification-read]').forEach(b=>b.onclick=async()=>{
  try{await api('/api/student/notifications/read',{method:'PUT',body:JSON.stringify({notification_id:Number(b.dataset.notificationRead)})});await loadStudentNotifications()}
  catch(e){el('dashError').textContent=e.message}
 });
}
el('notificationBell').addEventListener('click',()=>el('notificationCentre').scrollIntoView({behavior:'smooth',block:'start'}));
el('markAllNotificationsRead').addEventListener('click',async()=>{
 try{await api('/api/student/notifications/read',{method:'PUT',body:JSON.stringify({})});await loadStudentNotifications()}
 catch(e){el('dashError').textContent=e.message}
});


async function loadPerformanceReport(){
 const r=await api('/api/student/performance-report'),o=r.overall||{},q=r.question_summary||{};
 el('reportTests').textContent=o.total_tests||0;
 el('reportAverage').textContent=pct(o.average_percentage);
 el('reportBest').textContent=pct(o.best_percentage);
 el('reportAccuracy').textContent=pct(q.accuracy);
 const subjects=r.subjects||[],topics=r.topics||[],recent=r.recent||[];
 el('reportSubjects').innerHTML=subjects.length?subjects.map(x=>`<div class="report-row"><div style="flex:1;min-width:0"><b>${htmlSafe(x.subject)}</b><div class="report-bar"><span style="width:${Math.max(0,Math.min(100,Number(x.average_percentage)||0))}%"></span></div><small>${x.tests} completed test(s)</small></div><b class="report-score">${pct(x.average_percentage)}</b></div>`).join(''):'<div class="empty">Complete a test to see subject performance.</div>';
 el('reportTopics').innerHTML=topics.length?topics.map(x=>`<div class="report-row"><div><b>${htmlSafe(x.topic)}</b><br><small>${htmlSafe(x.subject)} · ${x.tests} test(s)</small></div><b class="report-score">${pct(x.average_percentage)}</b></div>`).join(''):'<div class="empty">No topic performance data yet.</div>';
 el('reportRecent').innerHTML=recent.length?recent.map(x=>`<div class="report-row"><div><b>${htmlSafe(x.title)}</b><br><small>${htmlSafe(x.subject)} · ${htmlSafe(x.submitted_at)}</small></div><b class="report-score">${pct(x.percentage)}</b></div>`).join(''):'<div class="empty">No completed tests yet.</div>';
}
el('downloadPerformanceReport').addEventListener('click',async()=>{
 const report=el('performanceReport');
 const win=window.open('','_blank','width=900,height=700');
 if(!win){el('reportNote').textContent='Allow pop-ups to print or save your report as PDF.';return}
 const printable=report.cloneNode(true);
 printable.querySelector('#downloadPerformanceReport')?.remove();
 win.document.write(`<!doctype html><html><head><title>KoupLab Student Performance Report</title><meta charset="utf-8"><style>body{font:14px Arial,sans-serif;color:#24352b;padding:28px}h2,h3{margin:8px 0}article{border:1px solid #dce8df;border-radius:10px;padding:14px;margin:12px 0}.dash-grid{display:grid;grid-template-columns:repeat(2,1fr);gap:12px}.metric{border:1px solid #dce8df;padding:12px;border-radius:8px}.metric strong{display:block;font-size:24px;margin-top:8px}.report-row{display:flex;justify-content:space-between;padding:9px 0;border-bottom:1px solid #ddd}.report-bar{height:7px;background:#eee;margin-top:5px}.report-bar span{display:block;height:100%;background:#55a878}.muted2,small{color:#64766a}@media print{button{display:none}}</style></head><body>${printable.innerHTML}</body></html>`);
 win.document.close();win.focus();setTimeout(()=>win.print(),400);
});

(async()=>{try{await Promise.all([loadStudentDoubts(),loadStudyPlanner(),loadStudentNotifications(),loadPerformanceReport(),loadAnalytics(),loadEngagement(),loadRevision(),loadPractice(),loadAchievements(),loadVisualLearning()])}catch(e){el('dashError').textContent=e.message}})();

/* Phase 3.16 — Visual Learning Experience */
async function loadVisualLearning(){
 const host=el('learningPath'); if(!host)return;
 const palette=[
  {icon:'∑',color:'#237b55',tint:'#e7f5eb',desc:'Build concepts and solve problems'},
  {icon:'⌘',color:'#3972a5',tint:'#eaf2fb',desc:'Understand computers and technology'},
  {icon:'文',color:'#9868a7',tint:'#f4edf8',desc:'Develop language and grammar skills'},
  {icon:'◈',color:'#b17a35',tint:'#fbf2e5',desc:'Strengthen logic and reasoning'},
  {icon:'◎',color:'#387e91',tint:'#e9f5f7',desc:'Explore general awareness and knowledge'},
  {icon:'✦',color:'#ad6b55',tint:'#fbefeb',desc:'Prepare with focused practice'}
 ];
 try{
  const subjects=await api('/api/subjects');
  if(!Array.isArray(subjects)||!subjects.length){host.innerHTML='<div class="learning-empty">Your learning subjects will appear here when they are published.</div>';return;}
  host.innerHTML=subjects.map((s,i)=>{
   const p=palette[i%palette.length],name=s.name||'Subject',slug=encodeURIComponent(s.slug||'');
   return `<a class="learning-card" href="/subjects/${slug}" style="--subject-color:${p.color};--subject-tint:${p.tint}" aria-label="Explore ${safe(name)}"><div class="learning-card-top"><span class="learning-symbol" aria-hidden="true">${p.icon}</span><span class="learning-arrow" aria-hidden="true">↗</span></div><h3>${safe(name)}</h3><p>${p.desc}</p><div class="learning-card-foot"><span>Start learning&nbsp; →</span><span>${Number(s.chapter_count||0)} chapters</span></div></a>`;
  }).join('');
 }catch(err){host.innerHTML='<div class="learning-empty">Learning paths could not be loaded. Please refresh to try again.</div>';}
}
