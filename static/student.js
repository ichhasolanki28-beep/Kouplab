const $=id=>document.getElementById(id);const err=$('studentError');function tab(which){$('loginForm').hidden=which!=='login';$('registerForm').hidden=which!=='register';$('loginTab').classList.toggle('active',which==='login');$('registerTab').classList.toggle('active',which==='register');err.textContent='';}async function send(url,data){const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});let d={};try{d=await r.json()}catch{}if(!r.ok)throw Error(d.detail||'Request failed');location.href=d.redirect||'/student/dashboard';} $('loginTab').onclick=()=>tab('login');$('registerTab').onclick=()=>tab('register');$('loginForm').onsubmit=e=>{e.preventDefault();const f=new FormData(e.target);send('/api/student/login',{email:f.get('email'),password:f.get('password')}).catch(x=>err.textContent=x.message)};$('registerForm').onsubmit=e=>{e.preventDefault();const f=new FormData(e.target);send('/api/student/register',{name:f.get('name'),email:f.get('email'),password:f.get('password')}).catch(x=>err.textContent=x.message)};fetch('/api/student/me').then(r=>{if(r.ok)location.href='/student/dashboard'}).catch(()=>{});
// Password visibility controls for student login and registration.
document.querySelectorAll('[data-password-toggle]').forEach(button=>{
  button.addEventListener('click',()=>{
    const input=document.getElementById(button.dataset.passwordToggle);
    if(!input)return;
    const showing=input.type==='password';
    input.type=showing?'text':'password';
    button.setAttribute('aria-label',showing?'Hide password':'Show password');
    button.setAttribute('aria-pressed',String(showing));
    button.innerHTML=showing
      ? '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m3 3 18 18M10.6 10.6a2 2 0 0 0 2.8 2.8"/><path d="M9.9 5.2A10.8 10.8 0 0 1 12 5c6.4 0 10 7 10 7a17 17 0 0 1-3.1 3.8M6.2 6.2C3.5 8.1 2 12 2 12s3.6 7 10 7a10 10 0 0 0 3-.5"/></svg>'
      : '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/></svg>';
  });
});
// Prevent spaces from being entered or pasted into newly-created passwords.
const registerPassword=document.getElementById('registerPassword');
if(registerPassword){
  registerPassword.addEventListener('keydown',e=>{if(e.key===' ')e.preventDefault();});
  registerPassword.addEventListener('input',()=>{const pos=registerPassword.selectionStart;const clean=registerPassword.value.replace(/\s/g,'');if(clean!==registerPassword.value){registerPassword.value=clean;registerPassword.setSelectionRange(Math.max(0,pos-1),Math.max(0,pos-1));}});
}
