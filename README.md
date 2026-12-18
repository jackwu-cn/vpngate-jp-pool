# vpngate-jp-pool

日本家宽节点池（VPN Gate 公开志愿者节点）+ FlClash / Clash Verge Rev 脚本，GitHub Actions 每 6 小时自动刷新，raw 链接永久有效。

链路：`设备 -> 机场节点（前置）-> 日本家宽节点 -> 网站`，出口是日本家庭宽带 IP。

## 安全边界

- 本仓库**只含公开节点**，不含机场订阅链接和任何凭据。机场订阅只填在你本地的 FlClash 里，**不要**提交到这个公开仓库。
- 日本池只保留 TCP 节点（多数机场不转发 UDP）；`public-vpn` 公共段被拆到 `providers/jp-spare.yaml`，不进自动切换。
- 家宽全灭时断开（fail-closed），不会静默降级成机场机房 IP。
- 节点是志愿者家里的电脑：重要账号、密码、支付不要走这条线。注册/登录用「家宽手动」钉一个节点，全程不换 IP。
- 客户端内核需 >= Mihomo 1.19.34；FlClash 0.9.6（Concord 内核）已适配（客户端证书重签为 v3）。

## 两种用法（二选一）

### A. FlClash 扩展脚本（推荐，不用改机场订阅）

1. FlClash 里正常导入机场订阅，选中它。
2. 长按该订阅 -> 扩展 -> 脚本 -> 前往配置脚本 -> ＋ -> 通过 URL 导入：
   `https://raw.githubusercontent.com/jackwu-cn/vpngate-jp-pool/main/flclash-jp-inline.js`
   （raw 直连不通时，先用机场订阅连上再导入，或用文件导入。）
3. 回到扩展页选中该脚本，重新应用配置。
4. 代理页选「节点选择 -> 日本家宽」，查出口 IP 应为日本住宅运营商。
5. 池子每 6 小时自动刷新；脚本是节点内嵌版，隔几天用同一链接重新导入一次即可换新池。

### A2. Clash Verge Rev 扩展脚本

订阅页右键机场订阅 -> 编辑脚本，粘贴
`https://raw.githubusercontent.com/jackwu-cn/vpngate-jp-pool/main/clash-verge-jp-inline.js`
的全部内容保存，重新点选订阅生效。

### B. 独立配置文件

下载 `flclash.yaml`，替换 `__AIRPORT_SUB_URL__` 和两处 `__GITHUB_USER__` 后，
在 FlClash 里用文件方式导入。替换后的文件含机场凭据，不要外传、不要提交到仓库。

## 自动刷新

`.github/workflows/update-jp-pool.yml` 每 6 小时运行一次：
拉 VPN Gate 官方清单（失败时用带 SHA-256 校验的公开镜像快照兜底）->
用上游 [erick-hj010/vpngate-auto-sub](https://github.com/erick-hj010/vpngate-auto-sub)
的 `build_clash.py` 生成日本 TCP 池 -> 拆分主池/备胎 -> 有变化才提交。

内嵌脚本随池子一起提交，raw 链接永久有效、内容自动更新。

注意：GitHub 对公开仓库的定时任务在仓库长期无活动后可能停用，
偶尔到 Actions 页手动 Run workflow 一次即可恢复。

## 文件

- `providers/jp-main.yaml` — 日本住宅主池（自动生成，勿手改）
- `providers/jp-spare.yaml` — 公共段备胎（自动生成，勿手改）
- `providers/report.json` — 本轮池子计数
- `flclash-jp-inline.js` — FlClash 扩展脚本（自动生成，勿手改）
- `clash-verge-jp-inline.js` — Clash Verge Rev 扩展脚本（自动生成，勿手改）
- `flclash.yaml` — 独立配置模板（占位符需本地替换）
- `scripts/split_pool.py` — 主池/备胎拆分脚本
