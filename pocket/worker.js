const version='echoid-pocket-1.1.0',shell='/pocket/offline.html'
async function refresh(){
 const r=await fetch(shell,{cache:'no-store',credentials:'omit'})
 if(!r.ok||!(await r.clone().text()).includes('window.echoidSync.pocket(true)'))throw Error('Missing companion')
 await (await caches.open(version)).put(shell,r)
}
self.addEventListener('install',e=>e.waitUntil(refresh().then(()=>self.skipWaiting())))
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()))
self.addEventListener('fetch',e=>{
 const u=new URL(e.request.url)
 if(e.request.mode!=='navigate'||e.request.method!=='GET'||u.origin!==location.origin||u.pathname!=='/'||u.search)return
 const live=fetch(e.request)
 e.waitUntil(live.then(r=>r.ok?refresh():null).catch(()=>{}))
 e.respondWith(live.then(r=>{if(r.status>=500)throw Error();return r}).catch(async()=>await (await caches.open(version)).match(shell)||Response.error()))
})
