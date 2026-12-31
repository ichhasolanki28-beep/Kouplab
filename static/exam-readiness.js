const el=id=>document.getElementById(id);
const esc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const pct=v=>`${Number(v||0).toFixed(1)}%`;
function bar(s){const n=Math.max(0,Math.min(100,Number(s.average_percentage)||0));return `<div class="er-bar"><b>${esc(s.subject)}</b><div class="er-track"><div class="er-fill" style="width:${n}%"></div></div><strong>${pct(n)}</strong></div>`}
async function load(){
 try{
  const r=await fetch("/api/student/exam-readiness",{credentials:"same-origin"});
  if(r.status===401){location.href="/student";return}
  const d=await r.json();if(!r.ok)throw Error(d.detail||"Could not load readiness data.");
  el("level").textContent=d.readiness_level;
  el("guidance").textContent=d.guidance;
  el("recent").textContent=pct(d.recent_average);
  el("overall").textContent=pct(d.overall_average);
  el("best").textContent=pct(d.best_score);
  el("count").textContent=d.completed_tests;
  el("band").innerHTML=d.score_planning_band?`<strong>${pct(d.score_planning_band.lower)} – ${pct(d.score_planning_band.upper)}</strong><span>Indicative practice range, based on your recent average</span>`:`<span class="er-muted">Complete a test to generate your planning band.</span>`;
  el("method").textContent=d.methodology;
  el("subjects").innerHTML=d.subjects.length?d.subjects.map(bar).join(""):`<div class="er-empty">Subject analysis will appear after you complete tests.</div>`;
  el("history").innerHTML=d.recent_tests.length?d.recent_tests.map(t=>`<tr><td>${esc(t.test_title)}</td><td>${esc(t.subject)}</td><td><b>${pct(t.percentage)}</b></td><td>${esc(t.submitted_at||"—")}</td></tr>`).join(""):`<tr><td colspan="4">No completed tests yet.</td></tr>`;
  el("rank").textContent=d.rank_note;
 }catch(e){el("level").textContent="Unable to load readiness";el("guidance").className="er-error";el("guidance").textContent=e.message}
}
load();