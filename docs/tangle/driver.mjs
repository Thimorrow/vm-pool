import { Sandbox } from '@tangle-network/sandbox'
import { readFileSync, lstatSync } from 'node:fs'
import { homedir } from 'node:os'
import { pathToFileURL } from 'node:url'

const cap = 0.10
const refFor = id => {
  if (!/^[a-zA-Z0-9_-]+$/.test(id ?? '')) throw Error('bad ID')
  return {id: 'tangle_' + id}
}
export async function run(client, [action,ref,pool,job,seconds], input = () => readFileSync(0,'utf8')) {
  const timeoutMs = 1000 * Number(seconds)
  const owns = b => b.metadata?.job === job && b.metadata?.pool === pool && b.metadata?.run === job
  async function checkBudget() {
    const plan = await client.subscription()
    if (plan.status !== 'active' || plan.overageAllowed !== false || !(plan.creditsAvailableUsd >= cap))
      throw Error('Requires at least USD 0.10 credit with overage disabled')
    if (process.env.VM_POOL_TANGLE_ALLOW_SPEND !== '1') throw Error('Tangle spending disabled')
  }
  if (action === 'plan') { await checkBudget(); return {} }
  if (action === 'find') {
    const matches = (await client.list({scope:'personal',run:job})).filter(owns)
    if (matches.length > 1) throw Error('ambiguous worker')
    return matches.length ? refFor(matches[0].id) : {}
  }
  if (action === 'create') {
    await checkBudget()
    const box = await client.create({
      metadata:{pool,job,run:job}, name:'vm-pool-'+job, ownerContext:'isolated',
      agent:false, secrets:[], privilege:'user', egressPolicy:{mode:'open'},
      resources:{cpuCores:2,memoryMB:4096,diskGB:20},
      maxSpendUsd:cap, idleTimeoutSeconds:900, maxLifetimeSeconds:3600,
      idempotencyKey:pool+'-'+job
    }, {timeoutMs:100000})
    return refFor(box.id)
  }
  if (!/^tangle_[a-zA-Z0-9_-]+$/.test(ref)) throw Error('bad ID')
  const id=ref.slice(7)
  const box=await client.get(id)
  if (!box || box.status==='deleted') {
    if (action==='state') return {gone:true}
    throw Error('missing worker')
  }
  if (box.id!==id || (pool && !owns(box)) || (!pool && !['exec','detach'].includes(action))) throw Error('ownership mismatch')
  if (action==='state') return {state:({running:'idle',stopped:'archived'})[box.status] || box.status, until:box.expiresAt?.toISOString() || ''}
  if (action==='delete') {
    await box.delete({until:'removed'})
    const remaining=await client.get(id)
    if (remaining && remaining.status!=='deleted') throw Error('delete unconfirmed')
    return {}
  }
  if (action==='pause' || action==='resume') {
    const target=action==='pause'?'stopped':'running'
    if (box.status!==target) {
      if (action==='pause') await box.stop()
      else { await checkBudget(); await box.resume() }
      await box.refresh()
      if (box.status!==target) throw Error('transition unconfirmed')
    }
    return {}
  }
  if (box.status!=='running') throw Error('worker inactive')
  const prefix='cd "$HOME" || exit 1\nexport PATH="$HOME/.local/bin:$PATH"\n'
  const cmd=action==='prepare'?readFileSync(new URL('./setup.sh',import.meta.url),'utf8'):input()
  if (action==='detach' || action==='input') {
    const i=cmd.indexOf('\n')
    if (action==='input' && i<0) throw Error('missing input')
    const proc=await box.process.spawnExact('/bin/bash',['-c',prefix+(action==='input'?cmd.slice(0,i):cmd)],
      action==='input'?{stdin:cmd.slice(i+1),timeoutMs}:{timeoutMs:0})
    if (action==='detach') return {started:proc.pid>0}
    if (await proc.wait()!==0) throw Error('input failed')
    return {}
  }
  if (!['prepare','exec'].includes(action)) throw Error('unknown action')
  const script=Buffer.from(prefix+cmd).toString('base64')
  const result=await box.exec('echo '+script+' | base64 -d | bash',{timeoutMs})
  if (action==='prepare' && result.exitCode!==0) throw Error('setup failed')
  return {ok:result.exitCode===0,stdout:result.stdout}
}

if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href){
  try {
    const path=homedir()+'/.config/vm-pool/tangle.key'
    const st=lstatSync(path)
    if(!st.isFile() || st.mode & 0o077) throw Error('unsafe key permissions')
    const client=new Sandbox({baseUrl:'https://sandbox.tangle.tools',apiKey:readFileSync(path,'utf8').trim()})
    console.log(JSON.stringify(await run(client,process.argv.slice(2))))
  } catch(e) {
    const reason=/^(Requires at least|Tangle spending disabled)/.test(e.message)?e.message:'operation failed'
    console.error('Tangle '+reason)
    process.exitCode=1
  }
}
