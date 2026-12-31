// Reuse the local sandbox fixture without loading the real SDK or any credentials.
import {spawnSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'
const fixture = fileURLToPath(new URL('./quietrobot-driver.py', import.meta.url))
const result = spawnSync('python3', [fixture, ...process.argv.slice(2)], {
  stdio: 'inherit', env: {...process.env, FAKE_TANGLE: '1'}
})
process.exitCode = result.status ?? 1
