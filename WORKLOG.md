# WORKLOG

## 2026-12-27 · 3.0.0 双核监控与分析

- 以公开主分支 `662b96e` 为基础重构导航、监控来源切换、概览、实时数据流和图表。支持快捷搜索、可折叠侧栏和手机布局。修复生产包冷启动的循环依赖，避免断线重连和历史回放产生速率尖峰。
- 新增双核流量分析、周期比较、小时热力图、浏览器本地预算、月底估算和 CSV。可靠性页可按出口和目标回溯成功率、P95、连续故障与恢复事件。两项分析均使用已有账本。
- sing-box 连接页新增组合筛选、冻结、对比、固定条件和历史跳转。历史合计与结果使用同一读取快照。Xray 详情改用独立只读事务，节点模式隐藏历史用户配额告警。
- 主机资源每 5 秒采样，内存保留一小时，浏览器按游标增量刷新。部署依赖增加 `psutil`，后端和静态资源需同步升级。只读预检不再写入本地凭据，首次部署可创建私有目录。
- 本地通过 185 项面板后端测试、2 项部署凭据测试及 37 项前端测试。以 sing-box 1.14.11、Xray 26.3.27 和 Mihomo 1.19.31 验证回环流量、原生统计和规则。Node 24 与 26 的未压缩生产资源逐文件一致。
- Chrome 验证单核与共存模式，覆盖桌面和 360 像素宽度下的 16 个 sing-box 与 17 个 Xray 监控页面。另在自定义子路径验证独立 Xray 无需 sing-box 凭据。预览中 sing-box 列表使用合成数据，真实 sing-box 流量单独验证。新增可手动运行的 `npm run smoke`，沿用现有 CI。
- 验证范围为本地环境。未执行远端推送或生产切换。

## 2026-11-23：修复 sing-box TLS 上游探测与来源统计

- 支持读取分文件配置，并按出站标签配置探测目标。修复 HTTPS 上游代理内的目标 TLS 握手，兼容预期认证响应和旧探测账本。
- 补充 Nginx Stream 共用 TCP 443 时的 AnyTLS 真实来源地址、Linux 回程路由和回滚说明。
- 通过 81 项面板测试，覆盖按出口选择探测目标及认证响应判断。

## 2026-11-02: Fix chart colors during initial page load

- Wait for page stylesheets before reading CSS theme tokens and mounting charts; report loading failures rather than caching empty colors.
- Read computed styles once per refresh and validate every theme color before publishing the palette.
- Add regression coverage for delayed, cached/disabled and failed stylesheet loads; all 11 frontend tests pass.
- Rebuild the tracked production assets. Production build and Safari visual checks passed for dark/light overview charts and the light map after reloading.

## 2026-11-23: Show CDN edges only when configured

- Treat loopback WebSocket inbounds as Nginx proxy entries unless deployment settings or an inbound override identify a CDN.
- Show the configured CDN provider when present and remove the fixed ESA label and port.
- Cover the default, gateway, provider and override cases, including the CDN gate notice, and rebuild the production assets.

## 可选管理模式与客户端规则

同步面板的浏览器管理、固定订阅与客户端规则，在当前主分支上集成。沿用已有监控部署入口，新增可选管理服务。
