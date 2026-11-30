const {test} = require('node:test');
const assert = require('node:assert/strict');
const {createBrowserSession} = require('../lambda/browser-session.js');
const active = {state:'ACTIVE',issuer:'https://issuer.example.test',subject:'owner',
  expires:Math.floor(Date.now()/1000)+7200,csrf:'synthetic-csrf'};
const reply = (body, status=200) => ({ok:status>=200&&status<300,status,json:async()=>body});

test('reload reconstructs only verified identity metadata, never browser OAuth tokens',async()=>{
  const calls=[];
  const session=createBrowserSession({request:async(url,options)=>{calls.push({url,options});return reply(active);}});
  await session.ensure();
  assert.equal(session.owner(),JSON.stringify([active.issuer,active.subject]));
  assert.equal(calls[0].url,'/session');
  assert.equal(calls[0].options.credentials,'same-origin');
  assert.doesNotMatch(JSON.stringify(calls),/Bearer|access_token|refresh_token/);
});

test('refresh-required bootstrap recovers read once, without extending session expiry',async()=>{
  let sessions=0,refresh=0,reads=0;
  const client=createBrowserSession({request:async url=>{
    if(url==='/auth/refresh'){refresh++;return reply({state:'ACTIVE'});}
    return reply(++sessions===1?{...active,state:'REFRESH_REQUIRED'}:active);
  }});
  const result=await client.read('/vacancies',{},async()=>{reads++;return reply({items:[]});});
  assert.equal(result.status,200);assert.equal(refresh,1);assert.equal(reads,1);
});

test('uncertain write is not automatically replayed; exact payload stays with caller',async()=>{
  const payload=JSON.stringify({requestId:'synthetic-uuid',decision:'INTERESTED'});
  let writes=0;
  const client=createBrowserSession({request:async(url,options)=>{
    if(url==='/feedback'){writes++;assert.equal(options.body,payload);throw TypeError('lost response');}
    return reply(active);
  }});
  await client.ensure();
  await assert.rejects(client.write('/feedback',payload),/lost response/);
  assert.equal(writes,1);
});

test('logout fences late read response and does not claim cancellation of a committed write',async()=>{
  let release,ended=0;
  const client=createBrowserSession({ended:()=>ended++,request:async url=>reply(url==='/logout'?{state:'ENDED'}:active)});
  const result=client.read('/vacancies',{},()=>new Promise(resolve=>{release=resolve;}));
  while(!release) await new Promise(resolve=>setImmediate(resolve));
  await client.logout();
  release(reply({items:[{title:'must not render'}]}));
  await assert.rejects(result,/Session changed/);
  assert.equal(ended,1);
});

test('storage failure is not a confirmed session end and does not erase owner namespace',async()=>{
  let unavailable=false,ended=0;
  const client=createBrowserSession({ended:()=>ended++,request:async()=>reply(unavailable?{}:active,unavailable?503:200)});
  await client.ensure();unavailable=true;
  await assert.rejects(client.ensure(),/temporarily unavailable/);
  assert.equal(client.owner(),JSON.stringify([active.issuer,active.subject]));
  assert.equal(ended,0);
});

test('ended shared cookie clears private authority and rejects reads',async()=>{
  let ended=0;
  const client=createBrowserSession({ended:()=>ended++,request:async()=>reply({state:'ENDED'})});
  await assert.rejects(client.read('/vacancies',{},()=>{throw Error('must not read');}),/Sign in/);
  assert.equal(ended,1);assert.equal(client.owner(),undefined);
});

test('denied read without refresh is not replayed',async()=>{
  let reads=0;
  const client=createBrowserSession({request:async()=>reply(active)});
  assert.equal((await client.read('/quality',{},async()=>{reads++;return reply({},403);})).status,403);
  assert.equal(reads,1);
});
