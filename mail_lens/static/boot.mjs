// Окно входа и ручной режим. Автономный HTML содержит приложение целиком.
const prompt=document.getElementById('steps')
const status=prompt?document.querySelector('[role=status]'):document.getElementById('loading')
function problem(){
  if(!status?.isConnected || (prompt&&!prompt.hidden))return
  status.textContent='Не удалось загрузить окно. Обновите страницу. Если это не помогло, откройте программу заново.'
}
const timer=setTimeout(problem,15000)
const entry=prompt?import('./connect.mjs'):import('./app.mjs')
entry.catch(problem).finally(()=>clearTimeout(timer))
