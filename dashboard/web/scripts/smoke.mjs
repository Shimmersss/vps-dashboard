// Opt-in exercise of the actual production bundle. Only log in to our fresh loopback fixture.
import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { existsSync } from 'node:fs'
import { readFile } from 'node:fs/promises'
import { createInterface } from 'node:readline'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright-core'

const local = fileURLToPath(new URL('../../../.venv/bin/python', import.meta.url))
const python = process.env.PYTHON || (existsSync(local) ? local : 'python3')
const script = fileURLToPath(new URL('../../dev/devserver.py', import.meta.url))
const xray = process.env.XRAY_TEST_BINARY
const preview = spawn(python, ['-B', script, '--port', '0', '--xray', xray || ''], { stdio: ['ignore', 'pipe', 'pipe'] })
const exit = once(preview, 'exit')
const errors = []
let log = '', browser
preview.stderr.on('data', buffer => { log = (log + buffer).slice(-3000) })
const lines = createInterface({ input: preview.stdout })
const timeout = setTimeout(() => preview.kill('SIGINT'), 30000)
try {
  const [line] = await Promise.race([once(lines, 'line'), exit])
  clearTimeout(timeout)
  const url = /^Preview: (http:\/\/localhost:\d+\/monitor\/) /.exec(line)?.[1]
  assert.ok(url, 'Loopback preview failed to start. ' + log)
  browser = await chromium.launch(process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : { channel: 'chrome' })
  const page = await browser.newPage({ viewport: { width: 1440, height: 950 }, colorScheme: 'light' })
  page.setDefaultTimeout(10000)
  page.on('pageerror', e => errors.push(e.message))
  page.on('console', msg => { if (msg.type() === 'error') errors.push(msg.text()) })
  page.on('response', res => { if (res.status() >= 400) errors.push(res.url() + ' ' + res.status()) })
  await page.goto(url)
  await page.fill('#username', 'dev')
  await page.fill('#password', 'dev-password')
  await page.click('button[type=submit]')
  await page.locator('.primary-stats').waitFor()
  if (xray) {
    const engine = page.getByLabel('监控来源')
    assert.equal(await engine.inputValue(), 'xray')
    await page.locator('[data-engine=xray] .throughput canvas').waitFor()
    await engine.selectOption('singbox')
  }
  await page.locator('.throughput canvas').waitFor()
  await page.keyboard.press('Control+k')
  await page.getByRole('combobox', { name: '搜索页面或操作' }).fill('预算')
  await page.keyboard.press('Enter')
  await page.locator('.heat .board').waitFor()
  await page.getByText('设置预算', { exact: true }).click()
  await page.locator('.editor input').fill('1024')
  await page.locator('.editor button[type=submit]').click()
  await page.reload()
  await page.getByText('调整预算', { exact: true }).waitFor()
  await page.getByText('14 天', { exact: true }).click()
  await page.waitForFunction(() => document.querySelectorAll('.heat .board button').length === 15 * 24)
  const saved = page.waitForEvent('download')
  await page.getByText('导出 CSV', { exact: true }).click()
  const csv = await readFile(await (await saved).path(), 'utf8')
  assert.equal(csv.trim().split('\n').length, 30)
  assert.doesNotMatch(csv, /223\.104\.1\.1|dev\.invalid|1024 GiB/)
  await page.locator('.nav-item[href="#/reliability"]').click()
  await page.locator('.matrix .cell').first().click()
  await page.locator('.strip button').nth(3).click()
  assert.equal(await page.locator('.strip button[aria-pressed=true]').count(), 1)
  await page.getByRole('button', { name: '切换深色' }).click()
  await page.setViewportSize({ width: 360, height: 800 })
  for (const [name, selector] of [['host', '.host .chart canvas'], ['live', '.table-wrap td .ip-link']]) {
    await page.getByRole('button', { name: '打开导航' }).click()
    await page.locator(`.nav-item[href="#/${name}"]`).click()
    await page.locator(selector).first().waitFor()
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 360)
  }
  await page.getByText('冻结快照', { exact: true }).click()
  await page.getByText('继续刷新', { exact: true }).waitFor()
  await page.getByRole('button', { name: '打开导航' }).click()
  await page.getByRole('button', { name: '退出登录' }).click()
  await page.locator('#username').waitFor()
  assert.deepEqual(errors, [])
  console.log('Passed cold boot, navigation, budget, CSV, reliability, mobile, live freeze and logout' + (xray ? ' with Xray' : ''))
} catch (e) {
  if (errors.length) console.error(errors)
  throw e
} finally {
  clearTimeout(timeout)
  lines.close()
  if (preview.exitCode == null && !preview.signalCode) preview.kill('SIGINT')
  await browser?.close()
  await exit
}
