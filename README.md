# My Eye on GitHub · 每日仓库雷达

每天自动采集 GitHub 上最值得看的仓库，生成一个离线可用的网页：看榜单、按类别查历史、一键复制 clone 命令或下载压缩包。

## 快速开始

```bash
./run.sh          # 采集一次 + 打开网页
```

或者直接双击 `web/index.html`（数据以 JS 文件形式加载，不需要起服务器）。
改完 `categories.py` 想让历史仓库重新归类，运行 `python3 collect.py --export-only`（不联网，只重新导出）。

## 每天看什么

| 榜单 | 含义 |
|---|---|
| ⭐ 星标总榜 Top 20 | GitHub 全站 star 最高的 20 个仓库（变化慢，主要当参考） |
| 🚀 增长榜 Top 20 | 按**日均新增 star**排序，候选来自：Trending 日/周/月榜、近 7 天新建高星仓、本工具自己的历史快照增量 |
| 🤖 AI 专项 Top 15 | 近 30 天新建、star 最高的 AI / 大模型 / Agent 仓 |
| 📡 WiFi 与无线专项 Top 15 | 近 30 天新建、star 最高的 WiFi / 无线 / OpenWrt / 软件无线电仓 |

每个仓库卡片上有：logo 图片、简介、语言、star、增长量、协议、话题，以及 **复制 clone 命令 / 下载 ZIP / 打开 GitHub / 官网** 按钮。

logo 的来源：优先用仓库 README 里的项目 logo（自动识别，剔除徽章、赞助商和第三方标识），
没有就退回到组织/作者头像，再没有就用仓库名首字母生成的色块。

## 按类别看历史

左侧类别列表点一下（或点卡片右上角的类别标签），进入该类别的历史归档：

- 该类别下**历史上采集到过的所有仓库**（含只在某一天上过榜的）
- 可按榜单筛选：全部 / ⭐总榜+🚀增长榜 / 单个榜单
- 可排序：star 数 / 最近上榜 / 首次收录 / 上榜次数
- 可导出：复制全部 clone 命令、导出 Markdown、下载 JSON

类别由 `categories.py` 里的关键词规则自动判定（WiFi/无线 → AI → 资料 → 安全 → 硬件 → 网络 → 媒体 → 开发工具 → 数据 → 后端 → 前端 → 语言 → 效率 → 其他）。
改规则后不用重新采集，下次导出会对全部历史仓库重新归类。

## 每天自动采集

现在由云端负责：GitHub Actions 每天北京时间 08:30 自动采集并提交数据，页面随之重新发布。
本机的 launchd 定时任务已经卸载（避免两边同时写数据）；需要在本机跑时用 `./run.sh`，或重装定时任务：

```bash
./install_daily.sh                       # 重装本机定时任务（默认 08:30）
launchctl start com.myeye.daily          # 立即跑一次
launchctl unload ~/Library/LaunchAgents/com.myeye.daily.plist && \
  rm ~/Library/LaunchAgents/com.myeye.daily.plist   # 卸载
```

重新安装或改时间：`HOUR=9 MINUTE=0 ./install_daily.sh`。运行日志在 `data/collect.log`。

## 装到手机上（PWA）

线上站点已经是 PWA，可以直接"安装"成 App：

1. 手机浏览器打开 https://zysps1.github.io/my-eye-on-github/
2. 浏览器菜单里选「添加到主屏幕 / 安装应用」
3. 之后从桌面图标打开就是全屏 App，没有浏览器地址栏

特性：
- 离线可用：Service Worker 会缓存页面和数据（`sw.js` 在站点根目录，作用域覆盖 `web/` 和 `data/`），
  断网时用上次缓存的内容打开；联网时永远取最新数据
- 折叠屏：页面按宽度自适应（手机单列、展开两列），`orientation: any` 允许任意方向
- 图标：`web/icons/`，由 `scripts/make_icons.py` 生成（需要 Pillow：`py scripts/make_icons.py`）
- 相关文件：`web/manifest.webmanifest`、`sw.js`、`web/icons/*`

注意：Service Worker 只在 https 或 localhost 下生效；本地双击 `web/index.html`（file://）时会跳过注册，页面照常能用。

## 部署到云端（GitHub Actions + Pages，免费）

电脑上装好 GitHub CLI 并登录后，在项目目录执行：

```bash
gh repo create <仓库名> --public --source=. --remote=origin --push   # 建公开仓库并推送
gh api -X POST repos/:owner/:repo/pages -f "source[branch]=main" -f "source[path]=/"   # 开启 Pages
```

然后打开 `https://<用户名>.github.io/<仓库名>/`（根目录 `index.html` 会自动跳到 `web/index.html`）。
如果 `gh api` 那步没权限，就去仓库 Settings → Pages，Source 选 "Deploy from a branch"，分支 `main`、目录 `/ (root)`。

仓库里已经带好：

- `.github/workflows/daily.yml`：每天北京时间 08:30 自动跑 `collect.py`，把 `data/` 提交回仓库；也可以在 Actions 页面手动点 "Run workflow"
- `.nojekyll`：让 Pages 原样发布静态文件
- 根目录 `index.html`：跳转页

可选的仓库 Secrets（Settings → Secrets and variables → Actions）：`LLM_API_KEY`、`LLM_BASE_URL`、`LLM_MODEL`，
配了走 LLM 翻译，不配走免 key 翻译接口。

注意事项：

- 免费版 Pages 只支持**公开仓库**，所以采集到的榜单是公开的（都是 GitHub 上的公开信息；`.env` 已被 `.gitignore` 排除）
- 公共仓库 60 天没有任何活动，定时任务会被自动停用；我们每天提交数据，正常不会触发；真停了去 Actions 页面点 Enable
- 上云之后建议卸载本机的 launchd 任务（命令见上一节），避免两边同时写数据

## 文件说明

```
collect.py          采集器（只用 Python 标准库）
categories.py       分类规则 + 专项榜单的"强关键词"严格判定
logos.py            从 README 里挑项目 logo
translate.py        英文简介 → 中文简介 + 一句话摘要（OpenAI 兼容接口）
.env.example        翻译配置模板，复制成 .env 填 key
web/index.html      页面
web/app.js          前端逻辑（无依赖、无构建）
web/style.css       样式
data/eye.db         SQLite：仓库 + 每天的上榜记录（历史都在这）
data/latest.js|json 今天的榜单
data/history.js|json 全部历史（页面归档视图用）
run.sh              采集 + 打开网页
install_daily.sh    安装/重装定时任务
```

常用参数：

| 命令 | 作用 |
|---|---|
| `python3 collect.py` | 完整采集一次并导出 |
| `python3 collect.py --export-only` | 不联网，只重新归类 + 导出（改完 `categories.py` 用） |
| `python3 collect.py --logos-only [--force-logos]` | 只补 logo（改完 `logos.py` 用 `--force-logos` 重查全部） |
| `python3 collect.py --no-logo` | 跳过 logo 抓取 |

## 去噪规则（专项榜单）

搜索接口会命中 README、topics 和宽泛词，所以入选专项榜单必须同时满足：

1. 仓库名或**描述开头 80 个字符内**出现该领域的强关键词（只在描述末尾提一句"支持 Wi-Fi"的不算）；
2. 描述不少于 20 个字符、不是纯链接、不含垃圾词（NSFW、空投、破解版……）；
3. 有代码语言（纯文档/合集不算）、star ≥ 50、未归档；
4. 不属于"学习与资料"类（awesome / 教程合集不进专项榜）。

另外几处专门修过的坑：`LoRA`（大模型微调）不等于 `LoRa`（无线电），必须和 radio/rf/gateway 等词共现才算；
`SDR`（视频的标准动态范围）不等于软件无线电；查询里去掉了 `wireless` 这种会把 AirPlay、无线打印带进来的宽泛词。

## 中文界面与中文简介

页面内容全部中文化：

- **简介**：采集时自动把英文简介译成中文，卡片上按「一句话摘要 → 中文简介」显示；
  英文原文默认收起，点卡片上的「查看英文原文」才展开。
- **话题标签**：只查术语表（`TOPIC_GLOSSARY`，约 200 条），命中就显示中文；
  没命中的都是技术名词/标识符（RTL-SDR、dsh-plugin 之类），保持原样——机翻会把 rust 译成「生锈」、
  python 译成「蟒蛇」，所以不做机翻。
- **界面文字**：榜单标题、按钮、统计、排序项全部中文；仓库名、语言名、协议（MIT）、产品名（GitHub、OpenWrt）
  属于专有名词，保留原文。

翻译后端按顺序尝试，用第一个可用的：

1. **LLM**（OpenAI 兼容接口，配了 `LLM_API_KEY` 就用）：能同时产出高质量的一句话摘要；
2. **Google 翻译**（免 key）；
3. **MyMemory**（免 key，有每日额度）。

没配 key 也能翻译，所以页面默认就是中文。翻译结果按英文原文缓存，原文不变不会重复翻译。
简介本来就是中文的会直接跳过。

想用 LLM 提升质量，就在项目目录建 `.env`（只在本机读取，采集器不会上传它）：

```
LLM_API_KEY=sk-xxxx
LLM_BASE_URL=https://api.openai.com/v1     # DeepSeek / Kimi / 通义 / GLM / OpenRouter / 本地 Ollama 换成对应地址
LLM_MODEL=gpt-4o-mini
```

配好后跑一次 `python3 collect.py --translate-only` 立刻生效；之后每天 08:30 的自动采集会顺带翻译新仓库。

| 命令 | 作用 |
|---|---|
| `python3 collect.py --translate-only` | 只翻译缺的仓库并重新导出 |
| `python3 collect.py --translate-only --force-translate` | 全部重译 |
| `python3 collect.py --no-translate` | 本次跳过翻译 |

## 字号

顶栏右侧有「小 / 中 / 大 / 特大」四档字号，默认是「大」（正文约 18.6px），
选择会记在浏览器本地存储里，下次打开沿用。

## 可选：提高 API 配额

不登录时 GitHub 搜索 API 限速 10 次/分钟，一次完整采集约 2 分钟（脚本已自动限速和重试）。
想更快就导出 token：`export GITHUB_TOKEN=ghp_xxx`（或 `GH_TOKEN`），脚本会自动加速并提高配额。

## 已知限制

- 简介、话题都已中文化；翻译走免 key 接口时质量是机翻水平，个别句子会生硬。想要更好的中文摘要，配 `LLM_API_KEY`。
- 话题标签只有术语表里的约 200 条会显示中文，其余技术名词保持原样。
- 免 key 翻译接口可能偶尔不通（尤其是本机网络受限时），那一天的仓库会先显示英文，下次采集自动补译。
- 增长榜的"日均新增"是估算：Trending 页面只给"今日/本周/本月新增"，新建仓按"star ÷ 仓库年龄"折算，所以新建仓会占一些名额。
- 专项榜单仍是关键词判定，个别仓库（例如"用 Wi-Fi 共享 USB 打印机"）严格说不是无线通信项目，但确实用到 Wi-Fi。
- 搜索接口有个坑：OR 组里混用多词短语（如 `"machine learning"`）会整条返回 0 结果，所以查询里 OR 组只用单词，短语单独发一条。
- 归类是"主类别"制：一个仓库只归一类（按规则优先级）。
- logo 靠 README 里的图片名/alt 判定，个别仓库会挑到 banner 图；卡片加载失败或超时会自动回退到头像/字母块。
