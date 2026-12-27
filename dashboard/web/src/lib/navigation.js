// One catalogue for the sidebar, command palette, URL resolver and engine-specific titles.
export const ROUTES = [
  { name: 'overview', title: '概览', group: '监控', icon: 'overview', keywords: '首页 总览 home' },
  { name: 'xray', title: '节点列表', group: '监控', icon: 'server' },
  { name: 'live', title: '实时连接', xrayTitle: '实时速率', group: '监控', icon: 'live', keywords: '带宽 吞吐' },
  { name: 'host', title: '主机资源', group: '监控', icon: 'cpu', shared: true, keywords: 'cpu ram load memory 内存 磁盘 负载' },
  { name: 'network', title: '网络质量', xrayTitle: '网络状态', group: '监控', icon: 'network', keywords: '网卡' },
  { name: 'topology', title: '链路拓扑', group: '监控', icon: 'topology' },
  { name: 'map', title: '地理分布', xrayTitle: '出口分布', group: '监控', icon: 'map', keywords: '地图' },
  { name: 'insights', title: '流量分析', group: '分析', icon: 'insights', shared: true, keywords: '用量 预算 热力图 预测 趋势 traffic' },
  { name: 'reliability', title: '可靠性', group: '分析', icon: 'reliability', shared: true, keywords: '故障 回溯 成功率 延迟 p95 探测' },
  { name: 'clients', title: '客户端', xrayTitle: '用户与来源', group: '分析', icon: 'clients', keywords: '用户 ip' },
  { name: 'history', title: '连接历史', xrayTitle: '流量记录', group: '分析', icon: 'history' },
  { name: 'daily', title: '每日流量', group: '分析', icon: 'daily', keywords: '日历' },
  { name: 'exits', title: '出口节点', group: '管理', icon: 'exits', keywords: '探测' },
  { name: 'alerts', title: '告警', group: '管理', icon: 'alerts', shared: true, keywords: '报警 通知' },
  { name: 'bans', title: '访问控制', group: '管理', icon: 'bans', keywords: '封禁 黑名单' },
  { name: 'manage', title: '服务器管理', group: '管理', icon: 'server', shared: true, feature: 'management', keywords: '订阅' },
  { name: 'rules', title: '代理规则', group: '管理', icon: 'rules', shared: true, feature: 'client_rules' },
  { name: 'security', title: '会话与审计', group: '管理', icon: 'security', shared: true, keywords: '登录 安全' },
  { name: 'system', title: '系统与设置', group: '管理', icon: 'system', keywords: '证书' },
]

export function availableRoutes(engine, features = {}, nodeOnly = false) {
  const xray = engine === 'xray'
  return ROUTES.filter(r => (!r.feature || features[r.feature]) && (xray || r.name !== 'xray'))
    .map(r => ({
      ...r,
      title: xray && r.name === 'clients' && nodeOnly ? '在线节点' : xray && r.xrayTitle || r.title,
      view: xray && !r.shared && !(r.name === 'bans' && features.xray_bans) ? 'xrayMain' : r.name,
    }))
}

export function matchingCommands(items, query) {
  const words = query.toLowerCase().trim().split(/\s+/)
  return items.filter(item => {
    const text = [item.title, item.name, item.group, item.keywords].join(' ').toLowerCase()
    return words.every(word => text.includes(word))
  })
}
