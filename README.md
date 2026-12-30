# e-show-sites

每 2 小时自动从 `https://www.ziyuanzu.com/download/ziyuanzu-cms-interfaces.json` 抓取采集接口列表，转换成 [EdNovas/e-show](https://github.com/EdNovas/e-show) 可直接使用的 `db.json`，并通过 GitHub Actions 自动提交同步到本仓库。

## 文件说明

| 文件 | 用途 |
| --- | --- |
| `db.json` | **e-show 直接可用的站点配置**，格式 `{ "sites": [{ "key", "name", "api" }] }` |
| `sites-meta.json` | 转换后的完整元数据（含 uptime / speed / totalResources / 源 SHA256 / 更新时间），便于筛选与追溯 |
| `source/ziyuanzu-cms-interfaces.json` | 每次同步的原始快照 |
| `scripts/sync.py` | 零依赖 Python 脚本：抓取、校验、去重、生成稳定 key、排序、写文件 |
| `.github/workflows/sync.yml` | 每 2 小时（UTC `0 */2 * * *`）定时运行，数据有变化才提交 |

## 在 e-show 中使用

方式一：远程配置（推荐，e-show 会自动缓存 5 分钟）

```env
REMOTE_DB_URL=https://raw.githubusercontent.com/f1161291/e-show-sites/main/db.json
```

方式二：Vercel 部署，使用 `SITES_JSON` 指向同一文件（或填入其 JSON 内容 / Base64）。

方式三：手动把本仓库的 `db.json` 覆盖到 e-show 项目根目录的 `db.json`，然后重启服务。

## 适配规则

- 仅保留 `apiType: json` 且 `api` 为合法 `http(s)` 地址的条目，去掉 query/fragment 以便 e-show 追加 `?ac=...`。
- 按规范化 API 地址去重；同名站点自动加 `(1)`、`(2)` 后缀避免混淆。
- `key` 由域名 + 路径 + API 哈希生成，跨次同步保持稳定（避免 e-show 的观看历史/收藏/片名索引因 key 变动失效）。
- 按 `fast → medium → slow`、资源量、在线率排序，优质线路优先。
- 不写入 `active` 字段（e-show 默认启用；如需停用某站，在 e-show 侧自行维护或提交过滤规则）。
- 抓取失败或解析结果少于 5 条时脚本非零退出且**不覆盖**已有 `db.json`，保证线上配置不被破坏。

## 本地手动运行

```bash
python scripts/sync.py
```

可选环境变量：`SOURCE_URL`、`HTTP_TIMEOUT`（默认 25 秒）、`HTTP_RETRIES`（默认 3）、`MIN_SITES`（默认 5）。

## 定时说明

- GitHub Actions 的 `schedule` 使用 UTC，实际执行在整点后可能有数分钟延迟（GitHub 高峰期限流）。
- 可在仓库 **Actions → Sync e-show sites (every 2 hours) → Run workflow** 手动触发。
- GitHub 对长期无活动的仓库会暂停定时任务；若发现停止更新，手动触发一次或查看 Actions 页的提示即可恢复。

## 免责声明

本仓库仅同步公开的采集接口地址配置，不存储、不发布、不传播任何音视频内容，也不保证各接口可用性或合法性。使用者应自行确认所接入接口的合法性，并遵守所在地区法律法规；项目本身仅用于 Node.js / Vue 3 技术学习。
