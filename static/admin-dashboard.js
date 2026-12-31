const $=id=>document.getElementById(id);let data={subjects:[],chapters:[],topics:[]};
async function api(url,options={}){const r=await fetch(url,{...options,headers:{'Content-Type':'application/json',...(options.headers||{})}});let d={};try{d=await r.json()}catch{}if(r.status===401){location.replace('/admin/login');throw Error('Please log in again.')}if(!r.ok)throw Error(d.detail||'Request failed');return d}
function msg(t,error=false){$('message').textContent=t;$('message').style.background=error?'#fff0ef':'#f1f7f3';}
function slugify(s){return s.toLowerCase().trim().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'')}
$('subjectName').addEventListener('input',()=>{if(!$('subjectId').value)$('subjectSlug').value=slugify($('subjectName').value)});
function fillSelects(){ $('chapterSubject').innerHTML=data.subjects.map(s=>`<option value="${s.id}">${esc(s.name)}</option>`).join('');$('topicChapter').innerHTML=data.chapters.map(c=>`<option value="${c.id}">${esc(c.subject_name)} — ${esc(c.title)}</option>`).join('');$('noteTopic').innerHTML=data.topics.map(t=>`<option value="${t.id}">${esc(t.subject_name)} — ${esc(t.chapter_title)} — ${esc(t.title)}</option>`).join('');}
function esc(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
function render(){fillSelects();$('subjectsList').innerHTML=data.subjects.map(s=>`<div class="item"><div><b>${esc(s.name)}</b><small>/${esc(s.slug)} · ${s.chapter_count??data.chapters.filter(c=>c.subject_id===s.id).length} chapters</small></div><div class="item-actions"><button onclick="editSubject(${s.id})">Edit</button><button class="danger" onclick="removeItem('subjects',${s.id})">Delete</button></div></div>`).join('')||'<p class="muted">No subjects yet.</p>';
$('chaptersList').innerHTML=data.chapters.map(c=>`<div class="item"><div><b>${esc(c.title)}</b><small>${esc(c.subject_name)} · ${data.topics.filter(t=>t.chapter_id===c.id).length} topics</small></div><div class="item-actions"><button onclick="editChapter(${c.id})">Edit</button><button class="danger" onclick="removeItem('chapters',${c.id})">Delete</button></div></div>`).join('')||'<p class="muted">No chapters yet.</p>';
$('topicsList').innerHTML=data.topics.map(t=>`<div class="item"><div><b>${esc(t.title)}</b><small>${esc(t.subject_name)} → ${esc(t.chapter_title)}</small></div><div class="item-actions"><button onclick="editTopic(${t.id})">Edit</button><button class="danger" onclick="removeItem('topics',${t.id})">Delete</button></div></div>`).join('')||'<p class="muted">No topics yet.</p>';}
async function load(){await api('/api/admin/session');data=await api('/api/admin/content');render();await loadNotes();await loadNewsAdmin();await loadTests();await loadQuestionBank();await loadAttempts();msg('Content loaded. Changes are saved to your KoupLab database.');}
function resetSubject(){$('subjectForm').reset();$('subjectId').value='';$('subjectIcon').value='book-open';$('subjectOrder').value=0;$('subjectHeading').textContent='Add subject';}
function resetChapter(){$('chapterForm').reset();$('chapterId').value='';$('chapterOrder').value=0;$('chapterHeading').textContent='Add chapter';}
function resetTopic(){$('topicForm').reset();$('topicId').value='';$('topicOrder').value=0;$('topicHeading').textContent='Add topic';}
function editSubject(id){const s=data.subjects.find(x=>x.id===id);$('subjectId').value=s.id;$('subjectName').value=s.name;$('subjectSlug').value=s.slug;$('subjectDescription').value=s.description||'';$('subjectIcon').value=s.icon||'book-open';$('subjectOrder').value=s.sort_order||0;$('subjectHeading').textContent='Edit subject';}
function editChapter(id){const c=data.chapters.find(x=>x.id===id);$('chapterId').value=c.id;$('chapterSubject').value=c.subject_id;$('chapterTitle').value=c.title;$('chapterOrder').value=c.sort_order||0;$('chapterHeading').textContent='Edit chapter';}
function editTopic(id){const t=data.topics.find(x=>x.id===id);$('topicId').value=t.id;$('topicChapter').value=t.chapter_id;$('topicTitle').value=t.title;$('topicNotes').value=t.notes_url||'';$('topicYoutube').value=t.youtube_url||'';$('topicOrder').value=t.sort_order||0;$('topicHeading').textContent='Edit topic';}
$('subjectForm').addEventListener('submit',async e=>{e.preventDefault();const id=$('subjectId').value;const body={name:$('subjectName').value,slug:$('subjectSlug').value,description:$('subjectDescription').value,icon:$('subjectIcon').value,sort_order:Number($('subjectOrder').value||0)};try{await api(id?`/api/admin/subjects/${id}`:'/api/admin/subjects',{method:id?'PUT':'POST',body:JSON.stringify(body)});resetSubject();await load();msg('Subject saved successfully.')}catch(e){msg(e.message,true)}});
$('chapterForm').addEventListener('submit',async e=>{e.preventDefault();const id=$('chapterId').value;const body={subject_id:Number($('chapterSubject').value),title:$('chapterTitle').value,sort_order:Number($('chapterOrder').value||0)};try{await api(id?`/api/admin/chapters/${id}`:'/api/admin/chapters',{method:id?'PUT':'POST',body:JSON.stringify(body)});resetChapter();await load();msg('Chapter saved successfully.')}catch(e){msg(e.message,true)}});
$('topicForm').addEventListener('submit',async e=>{e.preventDefault();const id=$('topicId').value;const body={chapter_id:Number($('topicChapter').value),title:$('topicTitle').value,notes_url:$('topicNotes').value,youtube_url:$('topicYoutube').value,sort_order:Number($('topicOrder').value||0)};try{await api(id?`/api/admin/topics/${id}`:'/api/admin/topics',{method:id?'PUT':'POST',body:JSON.stringify(body)});resetTopic();await load();msg('Topic saved successfully.')}catch(e){msg(e.message,true)}});
async function removeItem(kind,id){const labels={subjects:'subject and all its chapters/topics',chapters:'chapter and all its topics',topics:'topic'};if(!confirm(`Delete this ${labels[kind]}? This cannot be undone.`))return;try{await api(`/api/admin/${kind}/${id}`,{method:'DELETE'});await load();msg('Deleted successfully.')}catch(e){msg(e.message,true)}}
$('logout').addEventListener('click',async()=>{await fetch('/api/admin/logout',{method:'POST'});location.href='/admin/login';});
load().catch(e=>msg(e.message,true));

// Study material manager
let notes=[];
async function loadNotes(){notes=await api('/api/admin/notes');$('notesList').innerHTML=notes.map(n=>`<div class="item"><div><b>${esc(n.title)}</b><small>${esc(n.subject_name)} → ${esc(n.chapter_title)} → ${esc(n.topic_title)} · ${n.is_published?'Published':'Draft'} · ${n.pdf_filename?'PDF attached':'No PDF'}</small></div><div class="item-actions"><button onclick="editNote(${n.id})">Edit</button><button class="danger" onclick="removeNote(${n.id})">Delete</button></div></div>`).join('')||'<p class="muted">No study materials yet.</p>';}
function resetNote(){$('noteForm').reset();$('noteId').value='';$('noteHeading').textContent='Study Material Manager';}
function editNote(id){const n=notes.find(x=>x.id===id);$('noteId').value=n.id;$('noteTopic').value=n.topic_id;$('noteTitle').value=n.title;$('noteContent').value=n.content||'';$('noteYoutube').value=n.youtube_url||'';$('notePublished').checked=!!n.is_published;$('notePdf').value='';$('noteHeading').textContent='Edit study material';window.scrollTo({top:$('noteForm').getBoundingClientRect().top+window.scrollY-90,behavior:'smooth'});}
$('noteForm').addEventListener('submit',async e=>{e.preventDefault();const id=$('noteId').value;const body={topic_id:Number($('noteTopic').value),title:$('noteTitle').value,content:$('noteContent').value,youtube_url:$('noteYoutube').value,is_published:$('notePublished').checked};try{let result=await api(id?`/api/admin/notes/${id}`:'/api/admin/notes',{method:id?'PUT':'POST',body:JSON.stringify(body)});const noteId=id||result.id;const file=$('notePdf').files[0];if(file){const r=await fetch(`/api/admin/notes/${noteId}/pdf`,{method:'POST',headers:{'Content-Type':'application/pdf'},body:file});let d={};try{d=await r.json()}catch{}if(!r.ok)throw Error(d.detail||'PDF upload failed');}resetNote();await loadNotes();msg('Study material saved successfully.');}catch(err){msg(err.message,true)}});
async function removeNote(id){if(!confirm('Delete this study material and its uploaded PDF?'))return;try{await api(`/api/admin/notes/${id}`,{method:'DELETE'});await loadNotes();msg('Study material deleted.')}catch(e){msg(e.message,true)}}


// Phase 2.3 - Test manager
let tests=[], testQuestions=[];
function fillTestSelectors(){
  $('testSubject').innerHTML='<option value="">All subjects</option>'+data.subjects.map(s=>`<option value="${s.id}">${esc(s.name)}</option>`).join('');
  $('testChapter').innerHTML='<option value="">All chapters</option>'+data.chapters.map(c=>`<option value="${c.id}">${esc(c.subject_name)} — ${esc(c.title)}</option>`).join('');
  $('testTopic').innerHTML='<option value="">All topics</option>'+data.topics.map(t=>`<option value="${t.id}">${esc(t.subject_name)} — ${esc(t.chapter_title)} — ${esc(t.title)}</option>`).join('');
}
async function loadTests(){
  fillTestSelectors();
  tests=await api('/api/admin/tests');
  $('testsList').innerHTML=tests.map(t=>`<div class="item"><div><b>${esc(t.title)}</b><small>${esc(t.subject_name||'All subjects')} · ${t.question_count} questions · ${t.duration_minutes} min · −${t.negative_marks||0} wrong · ${t.is_pyq?'PYQ '+(t.exam_name||'')+' '+(t.exam_year||''): 'Practice'} · ${t.is_published?'Published':'Draft'}</small></div><div class="item-actions"><button onclick="selectTest(${t.id})">Questions</button><button onclick="editTest(${t.id})">Edit</button><button class="danger" onclick="deleteTest(${t.id})">Delete</button></div></div>`).join('')||'<p class="muted">No tests created yet.</p>';
  $('questionTest').innerHTML='<option value="">Select a test</option>'+tests.map(t=>`<option value="${t.id}">${esc(t.title)}</option>`).join('');
}
function resetTest(){ $('testForm').reset();$('testId').value='';$('testDuration').value=10;$('testMarks').value=1;$('testNegativeMarks').value=0;$('testExamName').value='';$('testExamYear').value='';$('testIsPyq').checked=false;$('testPublished').checked=false;$('testHeading').textContent='Create test';}
function editTest(id){const t=tests.find(x=>x.id===id);$('testId').value=t.id;$('testTitle').value=t.title;$('testDescription').value=t.description||'';$('testSubject').value=t.subject_id||'';$('testChapter').value=t.chapter_id||'';$('testTopic').value=t.topic_id||'';$('testDuration').value=t.duration_minutes;$('testMarks').value=t.marks_per_question;$('testNegativeMarks').value=t.negative_marks||0;$('testExamName').value=t.exam_name||'';$('testExamYear').value=t.exam_year||'';$('testIsPyq').checked=!!t.is_pyq;$('testPublished').checked=!!t.is_published;$('testHeading').textContent='Edit test';$('testManager').scrollIntoView({behavior:'smooth'});}
async function deleteTest(id){if(!confirm('Delete this test and all its questions?'))return;try{await api(`/api/admin/tests/${id}`,{method:'DELETE'});await loadTests();$('questionsList').innerHTML='';msg('Test deleted.')}catch(e){msg(e.message,true)}}
async function selectTest(id){$('questionTest').value=id;resetQuestion();await loadQuestions(id);}
async function loadQuestions(id){if(!id){$('questionsList').innerHTML='<p class="muted">Select a test to manage its questions.</p>';return;}testQuestions=await api(`/api/admin/tests/${id}/questions`);$('questionListHeading').textContent='Questions in selected test ('+testQuestions.length+')';$('questionsList').innerHTML=testQuestions.map((q,i)=>`<div class="item"><div><b>Q${i+1}. ${esc(q.question_text)}</b><small>Correct: ${q.correct_option} · ${esc(q.explanation||'No explanation')}</small></div><div class="item-actions"><button onclick="editQuestion(${q.id})">Edit</button><button class="danger" onclick="deleteQuestion(${q.id})">Delete</button></div></div>`).join('')||'<p class="muted">No questions yet.</p>';}
function resetQuestion(){ $('questionForm').reset();$('questionId').value='';$('questionHeading').textContent='Add MCQ question';$('questionOrder').value=0;}
function editQuestion(id){const q=testQuestions.find(x=>x.id===id);$('questionId').value=q.id;$('questionTest').value=q.test_id;$('questionText').value=q.question_text;$('optionA').value=q.option_a;$('optionB').value=q.option_b;$('optionC').value=q.option_c;$('optionD').value=q.option_d;$('correctOption').value=q.correct_option;$('questionExplanation').value=q.explanation||'';$('questionOrder').value=q.sort_order||0;$('questionHeading').textContent='Edit MCQ question';}
async function deleteQuestion(id){if(!confirm('Delete this question?'))return;try{await api(`/api/admin/questions/${id}`,{method:'DELETE'});await loadQuestions($('questionTest').value);await loadTests();msg('Question deleted.')}catch(e){msg(e.message,true)}}
$('testForm').addEventListener('submit',async e=>{e.preventDefault();const id=$('testId').value;const body={title:$('testTitle').value,description:$('testDescription').value,subject_id:$('testSubject').value?Number($('testSubject').value):null,chapter_id:$('testChapter').value?Number($('testChapter').value):null,topic_id:$('testTopic').value?Number($('testTopic').value):null,duration_minutes:Number($('testDuration').value),marks_per_question:Number($('testMarks').value),negative_marks:Number($('testNegativeMarks').value||0),exam_name:$('testExamName').value,exam_year:$('testExamYear').value?Number($('testExamYear').value):null,is_pyq:$('testIsPyq').checked,is_published:$('testPublished').checked};try{const result=await api(id?`/api/admin/tests/${id}`:'/api/admin/tests',{method:id?'PUT':'POST',body:JSON.stringify(body)});resetTest();await loadTests();if(!id&&result.id)await selectTest(result.id);msg('Test saved successfully.')}catch(err){msg(err.message,true)}});
$('questionForm').addEventListener('submit',async e=>{e.preventDefault();const id=$('questionId').value,testId=$('questionTest').value;if(!testId){msg('Select a test first.',true);return;}const body={question_text:$('questionText').value,option_a:$('optionA').value,option_b:$('optionB').value,option_c:$('optionC').value,option_d:$('optionD').value,correct_option:$('correctOption').value,explanation:$('questionExplanation').value,sort_order:Number($('questionOrder').value||0)};try{await api(id?`/api/admin/questions/${id}`:`/api/admin/tests/${testId}/questions`,{method:id?'PUT':'POST',body:JSON.stringify(body)});resetQuestion();await loadQuestions(testId);await loadTests();msg('Question saved successfully.')}catch(err){msg(err.message,true)}});
$('questionTest').addEventListener('change',e=>loadQuestions(e.target.value).catch(err=>msg(err.message,true)));
$('clearTest').addEventListener('click',resetTest);
$('clearQuestion').addEventListener('click',resetQuestion);
$('importQuestionsCsv').addEventListener('click',async()=>{
  const testId=$('questionTest').value, file=$('csvQuestionFile').files[0];
  if(!testId){msg('Select a test before importing questions.',true);return;}
  if(!file){msg('Choose a CSV file first.',true);return;}
  if(!file.name.toLowerCase().endsWith('.csv')){msg('Please select a .csv file.',true);return;}
  try{
    $('csvImportStatus').textContent='Reading and validating CSV…';
    const csvText=await file.text();
    const result=await api(`/api/admin/tests/${testId}/questions/import-csv`,{method:'POST',body:JSON.stringify({csv_text:csvText})});
    $('csvImportStatus').textContent=`Successfully imported ${result.imported} question(s).`;
    $('csvQuestionFile').value='';
    await loadQuestions(testId); await loadTests();
    msg(`Imported ${result.imported} questions successfully.`);
  }catch(err){$('csvImportStatus').textContent=err.message;msg(err.message,true);}
});

async function loadAttempts(){try{const rows=await api('/api/admin/attempts');$('attemptsList').innerHTML=rows.map(a=>`<div class="item"><div><b>${esc(a.title)}</b><small>${esc(a.exam_name||'Practice')} ${a.exam_year||''} · ${a.score}/${a.total_marks} · Correct ${a.correct_count}, wrong ${a.incorrect_count}, skipped ${a.unattempted_count} · ${esc(a.submitted_at||a.status)}</small></div><div class="item-actions"><b>${a.percentage}%</b></div></div>`).join('')||'<p class="muted">No student attempts yet.</p>';}catch(e){$('attemptsList').innerHTML=`<p class="muted">${esc(e.message)}</p>`;}}

// Current Affairs & Daily News management
function resetNews(){
  $('newsForm').reset(); $('newsId').value=''; $('newsPublished').checked=false;
  $('newsDate').value=new Date().toISOString().slice(0,10);
  $('newsHeading').textContent='Add current affairs update';
}
function editNews(id){
  const n=newsItems.find(x=>x.id===id); if(!n)return;
  $('newsId').value=n.id; $('newsTitle').value=n.title||''; $('newsCategory').value=n.category||'National';
  $('newsDate').value=n.published_on||''; $('newsSummary').value=n.summary||'';
  $('newsSource').value=n.source_url||''; $('newsPublished').checked=!!n.is_published;
  $('newsHeading').textContent='Edit current affairs update';
  $('newsForm').scrollIntoView({behavior:'smooth',block:'start'});
}
let newsItems=[];
async function loadNewsAdmin(){
  try{
    newsItems=await api('/api/admin/news');
    $('newsListAdmin').innerHTML=newsItems.map(n=>`<div class="item"><div><b>${esc(n.title)}</b><small>${esc(n.category||'Update')} · ${esc(n.published_on||'No date')} · ${n.is_published?'Published':'Draft'}</small></div><div class="item-actions"><button onclick="editNews(${n.id})">Edit</button><button class="danger" onclick="deleteNews(${n.id})">Delete</button></div></div>`).join('')||'<p class="muted">No current affairs updates yet.</p>';
  }catch(e){$('newsListAdmin').innerHTML=`<p class="muted">${esc(e.message)}</p>`;}
}
async function deleteNews(id){
  if(!confirm('Delete this news update permanently?'))return;
  try{await api(`/api/admin/news/${id}`,{method:'DELETE'});await loadNewsAdmin();await load();msg('News update deleted.');}
  catch(e){msg(e.message,true);}
}
$('newsForm').addEventListener('submit',async e=>{
  e.preventDefault(); const id=$('newsId').value;
  const body={title:$('newsTitle').value,category:$('newsCategory').value,summary:$('newsSummary').value,
    published_on:$('newsDate').value,source_url:$('newsSource').value,is_published:$('newsPublished').checked};
  try{await api(id?`/api/admin/news/${id}`:'/api/admin/news',{method:id?'PUT':'POST',body:JSON.stringify(body)});
    resetNews();await loadNewsAdmin();msg('Current affairs update saved successfully.');
  }catch(err){msg(err.message,true);}
});
$('clearNews').addEventListener('click',resetNews);
resetNews();


// Phase 3.3 — independent reusable question bank
let bankQuestions=[];
function fillBankSelectors(){
  const opts=data.subjects.map(x=>`<option value="${x.id}">${esc(x.name)}</option>`).join('');
  $('bankSubject').innerHTML='<option value="">Select subject</option>'+opts;
  $('bankFilterSubject').innerHTML='<option value="">All subjects</option>'+opts;
  $('bankChapter').innerHTML='<option value="">Select chapter</option>'+data.chapters.map(x=>`<option value="${x.id}">${esc(x.subject_name)} — ${esc(x.title)}</option>`).join('');
  $('bankTopic').innerHTML='<option value="">Select topic</option>'+data.topics.map(x=>`<option value="${x.id}">${esc(x.subject_name)} — ${esc(x.chapter_title)} — ${esc(x.title)}</option>`).join('');
}
async function loadQuestionBank(){
  fillBankSelectors();
  const p=new URLSearchParams(); if($('bankSearch').value.trim())p.set('q',$('bankSearch').value.trim());
  if($('bankFilterSubject').value)p.set('subject_id',$('bankFilterSubject').value);
  if($('bankFilterDifficulty').value)p.set('difficulty',$('bankFilterDifficulty').value);
  if($('bankFilterPyq').checked)p.set('pyq_only','true');
  bankQuestions=await api('/api/admin/question-bank?'+p.toString());
  $('bankQuestionsList').innerHTML=bankQuestions.map(q=>`<div class="item"><div><label style="display:flex;gap:8px;align-items:flex-start"><input class="bank-pick" type="checkbox" value="${q.id}" style="width:auto;margin-top:4px"><span><b>${esc(q.question_text)}</b><small>${esc(q.subject_name||'Unassigned')} · ${esc(q.chapter_title||'No chapter')} · ${esc(q.difficulty)} · ${q.is_pyq?'PYQ '+esc(q.exam_name||'')+' '+(q.exam_year||''): 'Practice'} · Answer ${q.correct_option}</small></span></label></div><div class="item-actions"><button onclick="editBankQuestion(${q.id})">Edit</button><button class="danger" onclick="deleteBankQuestion(${q.id})">Delete</button></div></div>`).join('')||'<p class="muted">No matching questions in the bank yet.</p>';
}
function resetBankForm(){ $('bankForm').reset();$('bankQuestionId').value='';$('bankDifficulty').value='Medium';$('bankFormHeading').textContent='Add question to bank'; }
function editBankQuestion(id){const q=bankQuestions.find(x=>x.id===id);if(!q)return;$('bankQuestionId').value=q.id;$('bankSubject').value=q.subject_id||'';$('bankChapter').value=q.chapter_id||'';$('bankTopic').value=q.topic_id||'';$('bankQuestionText').value=q.question_text;$('bankA').value=q.option_a;$('bankB').value=q.option_b;$('bankC').value=q.option_c;$('bankD').value=q.option_d;$('bankCorrect').value=q.correct_option;$('bankDifficulty').value=q.difficulty;$('bankExplanation').value=q.explanation||'';$('bankExamName').value=q.exam_name||'';$('bankExamYear').value=q.exam_year||'';$('bankIsPyq').checked=!!q.is_pyq;$('bankFormHeading').textContent='Edit bank question';$('questionBankManager').scrollIntoView({behavior:'smooth'});}
$('bankForm').addEventListener('submit',async e=>{e.preventDefault();const id=$('bankQuestionId').value;const body={subject_id:$('bankSubject').value?Number($('bankSubject').value):null,chapter_id:$('bankChapter').value?Number($('bankChapter').value):null,topic_id:$('bankTopic').value?Number($('bankTopic').value):null,question_text:$('bankQuestionText').value,option_a:$('bankA').value,option_b:$('bankB').value,option_c:$('bankC').value,option_d:$('bankD').value,correct_option:$('bankCorrect').value,explanation:$('bankExplanation').value,difficulty:$('bankDifficulty').value,exam_name:$('bankExamName').value,exam_year:$('bankExamYear').value?Number($('bankExamYear').value):null,is_pyq:$('bankIsPyq').checked};try{await api(id?`/api/admin/question-bank/${id}`:'/api/admin/question-bank',{method:id?'PUT':'POST',body:JSON.stringify(body)});resetBankForm();await loadQuestionBank();msg('Question bank entry saved.');}catch(err){msg(err.message,true);}});
async function deleteBankQuestion(id){if(!confirm('Delete this question from the independent bank? Copies already added to tests will remain.'))return;try{await api(`/api/admin/question-bank/${id}`,{method:'DELETE'});await loadQuestionBank();msg('Question deleted from bank.');}catch(e){msg(e.message,true);}}
$('clearBankForm').addEventListener('click',resetBankForm);
let bankSearchTimer; $('bankSearch').addEventListener('input',()=>{clearTimeout(bankSearchTimer);bankSearchTimer=setTimeout(()=>loadQuestionBank().catch(e=>msg(e.message,true)),250);});
['bankFilterSubject','bankFilterDifficulty','bankFilterPyq'].forEach(id=>$(id).addEventListener('change',()=>loadQuestionBank().catch(e=>msg(e.message,true))));
$('attachBankQuestions').addEventListener('click',async()=>{const testId=$('questionTest').value;const ids=[...document.querySelectorAll('.bank-pick:checked')].map(x=>Number(x.value));if(!testId){msg('Select a test in Test Management first.',true);return;}if(!ids.length){msg('Select at least one bank question.',true);return;}try{const r=await api(`/api/admin/tests/${testId}/questions/from-bank`,{method:'POST',body:JSON.stringify({question_ids:ids})});await loadQuestions(testId);await loadTests();msg(`Added ${r.added} question(s) to the selected test. Bank entries remain unchanged.`);}catch(e){msg(e.message,true);}});

$('importBankCsv').addEventListener('click',async()=>{const file=$('bankCsvFile').files[0];if(!file){msg('Choose a CSV file first.',true);return;}try{const csv_text=await file.text();const r=await api('/api/admin/question-bank/import-csv',{method:'POST',body:JSON.stringify({csv_text})});$('bankCsvFile').value='';await loadQuestionBank();msg(`Imported ${r.imported} question(s) into the independent bank.`);}catch(e){msg(e.message,true);}});


// Phase 3.12 — admin notification broadcast and delivery summary.
async function loadNotificationSummary(){
 try{
  const s=await api('/api/admin/notifications/summary');
  $('notificationSent').textContent=s.sent||0;
  $('notificationReached').textContent=s.students_reached||0;
  $('notificationRead').textContent=s.read_count||0;
  $('notificationUnreadAdmin').textContent=s.unread_count||0;
 }catch(e){$('notificationAdminMessage').textContent=e.message}
}
$('notificationBroadcastForm')?.addEventListener('submit',async e=>{
 e.preventDefault();const status=$('notificationAdminMessage');status.textContent='Sending…';
 try{
  const result=await api('/api/admin/notifications',{method:'POST',body:JSON.stringify({
   category:$('notificationCategory').value,title:$('notificationTitle').value.trim(),message:$('notificationBody').value.trim()
  })});
  status.textContent=`Notification sent to ${result.recipients} student(s).`;
  $('notificationBroadcastForm').reset();await loadNotificationSummary();
 }catch(err){status.textContent=err.message}
});
loadNotificationSummary();
