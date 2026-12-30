# e-show-sites

每 2 小时自动从 `https://www.ziyuanzu.com/download/ziyuanzu-cms-interfaces.json` 抓取采集接口列表，同时适配成以下两个项目可直接使用的配置，并通过 GitHub Actions 自动提交同步到本仓库：

- [EdNovas/e-show](https://github.com/EdNovas/e-show) → `db.json`
- [mtvpls/MoonTVPlus](https://github.com/mtvpls/MoonTVPlus) → `moontvplus-config.json` / `moontvplus-subscription.b58`

## 文件说明

| 文件 | 对应项目 | 用途 |
| --- | --- | --- |
| `db.json` | e-show | `{ "sites": [{ "key", "name", "api" }] }`，`REMOTE_DB_URL` 直接引用 |
| `moontvplus-config.json` | MoonTVPlus | `{ "cache_time": 7200, "api_site": { "<key>": { "key", "name", "api" } } }`，可读明文配置，用于 `INIT_CONFIG` 或后台粘贴 |
| `moontvplus-subscription.b58` | MoonTVPlus | 上面配置的 **Base58 编码**文本（无换行），用于 `CONFIG_SUBSCRIPTION_URL` 配置订阅 |
| `sites-meta.json` | 通用 | 转换后的完整元数据（uptime / speed / totalResources / 源 SHA256 / 更新时间），便于筛选与追溯 |
| `source/ziyuanzu-cms-interfaces.json` | 通用 | 每次同步的原始快照 |
| `scripts/sync.py` | 通用 | 零依赖 Python 脚本：抓取、校验、去重、生成稳定 key、排序、双目标输出 |
| `.github/workflows/sync.yml` | 通用 | 每 2 小时（UTC `0 */2 * * *`）定时运行，数据有变化才提交 |

## 在 e-show 中使用

远程配置（推荐，e-show 缓存 5 分钟）：

```env
REMOTE_DB_URL=https://raw.githubusercontent.com/f1161291/e-show-sites/main/db.json
```

Vercel 部署可改用 `SITES_JSON` 指向同一文件；也可手动下载 `db.json` 覆盖 e-show 根目录的 `db.json` 后重启。本地 `db.json` 建议保留作远程失败兜底，无需删除。

## 在 MoonTVPlus 中使用

方式一：配置订阅（推荐，支持自动更新）。MoonTVPlus 的 `CONFIG_SUBSCRIPTION_URL` 会拉取 **Base58 编码**的配置文件，因此指向本仓库的 `.b58` 文件：

```env
CONFIG_SUBSCRIPTION_URL=https://raw.githubusercontent.com/f1161291/e-show-sites/main/moontvplus-subscription.b58
```

也可在管理后台「配置订阅」中填入同一地址并手动拉取。

方式二：初始配置 `INIT_CONFIG`，内容为 `moontvplus-config.json` 的 JSON 字符串（或把该文件内容粘贴到管理后台「配置文件设置」中）。

> 注意：`CONFIG_SUBSCRIPTION_URL` 优先级高于 `INIT_CONFIG`；如果只希望导入一次，不要同时设置订阅 URL。

## 适配规则

- 仅保留 `apiType: json` 且 `api` 为合法 `http(s)` 地址的条目，去掉 query/fragment 以便追加 `?ac=...`。
- 按规范化 API 地址去重；同名站点自动加 `(1)`、`(2)` 后缀避免混淆。
- 稳定 `key`：由域名 + 路径 + API 哈希生成，跨次同步保持不变，避免观看历史/收藏/片名索引失效。
  - e-show 允许下划线；MoonTVPlus 要求小写字母/数字，因此其 `key` 去掉了下划线。
- 按 `fast → medium → slow`、资源量、在线率排序，优质线路优先。
- Base58 采用 Bitcoin 字母表（与 MoonTVPlus 使用的 `bs58` 包一致），文件末尾不带换行，避免解码失败。
- 抓取失败或解析结果少于 5 条时脚本非零退出且**不覆盖**任何已有配置，保证线上配置不被破坏。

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

本仓库仅同步公开的采集接口地址配置，不存储、不发布、不传播任何音视频内容，也不保证各接口可用性或合法性。使用者应自行确认所接入接口的合法性，并遵守所在地区法律法规；项目本身仅用于技术学习。
