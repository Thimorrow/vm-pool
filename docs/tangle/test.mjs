import test from 'node:test'
import assert from 'node:assert/strict'
import {run} from './driver.mjs'
function fixture(){
 const b={id:'sbx-1',metadata:{pool:'pool',job:'job',run:'job'},status:'running',
  stop(){this.status='stopped'},resume(){this.status='running'},refresh(){},delete(){this.status='deleted'}}
 const c={get:()=>b,list:()=>[b],subscription:()=>({status:'active',overageAllowed:false,creditsAvailableUsd:1})}
 const call=(op,input='')=>run(c,[op,'tangle_sbx-1','pool','job','60'],()=>input)
 return {b,c,call}
}
test('creation requires authorization and credit',async()=>{
 const {c,call}=fixture()
 delete process.env.VM_POOL_TANGLE_ALLOW_SPEND
 await assert.rejects(call('create'),/spending disabled/)
 process.env.VM_POOL_TANGLE_ALLOW_SPEND='1'
 c.create=o=>{assert.equal(o.maxSpendUsd,0.1);assert.equal(o.ownerContext,'isolated');assert.equal(o.agent,false);return {id:'x'}}
 assert.deepEqual(await call('create'),{id:'tangle_x'})
 c.subscription=()=>({status:'active',creditsAvailableUsd:0,overageAllowed:false})
 await assert.rejects(call('create'),/credit/)
})
test('metadata recovery and lifecycle',async()=>{
 process.env.VM_POOL_TANGLE_ALLOW_SPEND='1'
 const {call}=fixture()
 assert.equal((await call('find')).id,'tangle_sbx-1')
 await call('pause');assert.equal((await call('state')).state,'archived')
 await assert.rejects(call('exec'),/inactive/)
 await call('resume');assert.equal((await call('state')).state,'idle')
 await call('delete');assert.equal((await call('state')).gone,true)
})
test('foreign job cannot be deleted',async()=>{
 const {b,call}=fixture();b.metadata.job='another';await assert.rejects(call('delete'),/ownership/)
})
test('one-use input stays off argv',async()=>{
 const {b,call}=fixture()
 b.process={spawnExact(exe,args,opts){assert.equal(opts.stdin,'test-input');assert.ok(!args.join().includes('test-input'));return {wait:()=>0}}}
 await call('input','cat\ntest-input')
})
