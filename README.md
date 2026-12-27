# vps-dashboard

在同一个面板监控 **sing-box** 和 **Xray**。可单独部署任一核心，也可以同时接入两者。面板提供流量分析、连接排查、主机监控、链路拓扑、地理分布和告警。运维脚本通过 SSH 部署、验证和导出客户端配置。

## 3.0 新功能

- **[流量分析](docs/insights.md)** 可比较连续两期用量，定位小时峰值，设置本地月预算，查看月底估算并导出 CSV。
- **[可靠性](docs/reliability.md)** 把每个出口访问各目标的成功率、P95 耗时和失败事件放在一起。选中某一时段即可查看探测样本和同期告警。
- **[连接调查](docs/explorer.md)** 支持冻结 sing-box 实时快照、对比新增与消失的连接、组合筛选，再跳转到同组历史。
- **[主机资源](docs/dashboard.md#主机资源)** 同时显示 CPU、内存、负载、交换空间和磁盘读写，保留最近一小时的趋势。
- **导航与实时监控** 支持折叠侧栏、手机菜单和深浅主题。按 ⌘ K 或 Ctrl K 搜索页面和操作。sing-box 实时推送中断时，页面自动改用轮询并尝试恢复推送。

已有 2.x 站点请按[升级说明](docs/dashboard.md#升级到-30)同步更新后端和静态资源。需要在浏览器维护节点、固定订阅和客户端分流规则时，可启用[管理模式](BOOTSTRAP.md)。

本仓库是从私有运维项目自动生成的脱敏副本：域名、服务器地址、端口、凭据都已替换为示例值（`example.com`、RFC 5737 文档地址），也不含部署记录、客户端配置和验证数据。

## 两种核心的能力

| 能力 | sing-box（连接管理） | Xray（节点监控） |
| --- | --- | --- |
| 数据来源 | 原生 API 连接事件 | 原生只读 StatsService，默认 2 秒采样，`reset=false` |
| 流量 | 逐连接：来源 IP、目标、入站、出站 | 按实例 / 入站 / 用户（email）/ 出站：累计、今日、实时速率 |
| 在线 | 逐连接来源 IP | 按用户的在线地址（核心口径） |
| 拓扑 / 地图 | 客户端 → 入口 → 规则 → 出口 | 配置中的入站 / 出站与实测出口；不虚构客户端位置 |
| 历史 | 连接汇总、分钟 / 小时序列 | 独立账本：实例分钟 / 小时增量；节点、用户、出站的自然日统计 |
| 断开 / 封禁 | 单连接断开；iptables 封禁（TCP / UDP 入站）；CDN 回源网关 | 不能断开单连接；可选 iptables 封禁公网入站端口（`xray.access_control`），回环入口走同一个回源网关 |
| 出口探测 | 经各出站请求探测目标，trace 回显确认出口 IP | 同一套目标，只对能确定唯一出口的路由探测 |
| 告警 | 共用；单 IP 日流量阈值 | 共用；单用户日流量阈值 |
| 账号 / 审计 | 共用 | 共用 |

两种统计口径相互独立：Xray 缺失或过期的数据显示“未知”，不会用 sing-box 的数据补齐。

## 部署方式

| 模式 | site.json 设置 | 说明 |
| --- | --- | --- |
| 只用 sing-box | 默认 | 原有部署方式 |
| 只用 Xray | `settings.singbox.enabled=false`，并填写 `settings.xray.instances` | 先用 `enable-xray-stats.py` 打开回环统计接口；面板不需要 sing-box，默认没有防火墙权限 |
| 两者共存 | 保留 sing-box，再填写 `settings.xray.instances` | 首次打开默认显示 Xray，顶栏可切换来源 |

三种模式都用同一个部署脚本，它会先检查服务器，再备份，最后切换版本，失败会自动回滚；新服务器也能直接部署。详见 [部署模式](docs/deployment.md)。

## 文档

- [部署模式](docs/deployment.md)：三种模式的步骤、共存原则、验收与回退。
- [Xray 接入](docs/xray.md)：启用统计接口、手工安装、账本与探测规则、能力边界。
- [面板](docs/dashboard.md)：页面、统计口径、配置分层、封禁原理、发布流程。
- [运维脚本](docs/operations.md)：环境准备、`./ops` 用法、远端变更流程、脚本一览。

## 快速开始

```sh
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.lock -r dashboard/deploy/requirements.lock
.venv/bin/python -B dashboard/dev/devserver.py
```

打开 [本地预览](http://localhost:8790/monitor/)，使用 `dev` 和 `dev-password` 登录。预览只监听回环地址，sing-box 使用合成连接，主机资源来自本机。加上 `--xray /path/to/xray` 可同时启动一个本地 Xray 实例，查看回环流量的真实计数。按 Ctrl C 停止预览并清理临时数据。

## 部署预检

只在本地预览时可跳过以下步骤。首次部署时从示例创建配置。已有站点请保留原配置和 `exports/dashboard-access.json`，该文件包含原有登录和 API 凭据。首次连接主机时按[运维脚本说明](docs/operations.md)核对并保存 SSH 主机密钥。

```sh
cp -n .env.example .env && chmod 600 .env        # 填写 SSH 目标
cp -n dashboard/deploy/site.example.json dashboard/deploy/site.json   # 填写域名、路径和部署模式
./ops --check-local
./ops --test-connection
.venv/bin/python -B scripts/deploy-dashboard.py --check-only
```

## 测试

在仓库根目录准备上面的 Python 环境，安装 Node.js 24 或更高版本。将以下路径替换为本机可执行文件，原生集成测试会使用临时目录和回环地址。

```sh
.venv/bin/python -B -m unittest discover -s scripts/tests
cd dashboard/tests
SINGBOX_TEST_BINARY=/path/to/sing-box XRAY_TEST_BINARY=/path/to/xray MIHOMO_TEST_BINARY=/path/to/mihomo \
  ../../.venv/bin/python -B -W ignore::ResourceWarning -m unittest discover
cd ../web
npm ci
node --test tests/*.test.mjs
npm run build
```

sing-box 测试经 SOCKS 连接本地 HTTP 回显服务，核对连接事件、历史和流量分析。Xray 测试检查原生 gRPC 计数、在线地址和 Reality 握手。Mihomo 检查生成的客户端规则。未提供相应二进制路径时，相关可选测试会跳过。

构建后可在 `dashboard/web/` 手动运行 Chrome 测试，覆盖生产包冷启动、登录、搜索、预算、CSV、手机导航和退出。脚本自行启动并关闭回环预览服务。Chrome 位于非标准路径时可设置 `CHROME_PATH`。

```sh
npm run smoke
XRAY_TEST_BINARY=/path/to/xray npm run smoke
```

## 安全说明

- `.env`、`exports/`、`verification/`、`.ssh/`、`dashboard/deploy/site.json` 已在 `.gitignore` 中排除，这些文件里是凭据、节点配置和验证证据。
- 面板和各核心的 API 只监听回环地址，经已有 Nginx HTTPS 子路径访问。登录密码只存盐和 PBKDF2 哈希。
- 远端修改的约定：先只读核验，再备份；`sing-box check`、`xray run -test`、`nginx -t` 通过后才重启，并提前说明连接会瞬断。
- 可选的“国内入口检测”默认关闭；开启后只向公共探测平台提交无令牌的公开页面。
- 第三方数据与许可证：ip2region（Apache-2.0，见 `dashboard/deploy/geo/LICENSE-ip2region.md`），DB-IP Lite（CC BY 4.0）。
