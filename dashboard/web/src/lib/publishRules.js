import { get, post } from './api.js'

export async function publishRules(policy, revision) {
  const {job} = await post('api/manage/rules-save', {policy, revision})
  for (let attempt = 0; attempt < 120; attempt++) {
    const status = await get('api/manage/status', {engine: 'singbox'})
    const current = status.jobs.find(j => j.id === job.id)
    if (current && !['queued', 'running'].includes(current.state)) {
      if (current.state !== 'succeeded') throw new Error(current.error || '规则发布失败')
      return current
    }
    await new Promise(resolve => setTimeout(resolve, 500))
  }
  throw new Error('任务仍在后台运行，请刷新规则页查看结果')
}
