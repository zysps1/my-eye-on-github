#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""My Eye on GitHub — 每日仓库雷达（采集器）

每天采集四组榜单并写入 SQLite（data/eye.db），再导出给网页用的数据文件：

  top    星标总榜 Top 20        GitHub 搜索 API 按 star 排序
  growth 增长榜 Top 20          Trending(日/周/月) + 近 7 天新建高星仓 + 自建快照增量，
                                统一换算成「日均新增 star」排序
  ai     AI 专项 Top 15         近 30 天新建、star 最高的 AI 仓
  wifi   WiFi 专项 Top 15       近 30 天新建、star 最高的 WiFi/无线仓

只用 Python 标准库。设置环境变量 GITHUB_TOKEN 可提高 API 配额（可选）。
"""
import argparse
import json
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from html import unescape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import categories  # noqa: E402
import logos  # noqa: E402
import translate  # noqa: E402

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
WEB_DIR = ROOT / "web"
DB_PATH = DATA_DIR / "eye.db"

UA = "my-eye-on-github/1.0 (daily repo radar)"
TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
# 未登录时搜索 API 限速 10 次/分钟；带 token 时放宽
MIN_INTERVAL = 1.2 if TOKEN else 6.5
_last_request = 0.0

SPAM_RE = re.compile(
    r"nsfw|porn|onlyfans|airdrop|casino|betting|gambling|forex|crypto ?signal|"
    r"free (gift|iphone|crypto)|202[0-9] reviews and comparisons|"
    r"免费领取|空投|刷量|涨粉|引流|邀请码|破解版|keygen|serial key",
    re.I,
)
MIN_DESC = 20          # 描述太短的多半是占位或 SEO 堆词
SPECIAL_MIN_STARS = 50  # 专项榜单的最低 star
LOGO_REFRESH_DAYS = 7


# --------------------------------------------------------------------------- 网络
def _throttle():
    global _last_request
    wait = MIN_INTERVAL - (time.time() - _last_request)
    if wait > 0:
        time.sleep(wait)
    _last_request = time.time()


def http_get(url, accept=None, tries=3):
    headers = {"User-Agent": UA}
    if accept:
        headers["Accept"] = accept
    if TOKEN and "api.github.com" in url:
        headers["Authorization"] = f"Bearer {TOKEN}"
    last_err = None
    for attempt in range(tries):
        _throttle()
        try:
            with urllib.request.urlopen(
                urllib.request.Request(url, headers=headers), timeout=30
            ) as resp:
                return resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code in (403, 429):
                reset = e.headers.get("X-RateLimit-Reset")
                pause = 20 * (attempt + 1)
                if reset and reset.isdigit():
                    pause = max(5, min(90, int(reset) - int(time.time()) + 2))
                print(f"    限流({e.code})，{pause}s 后重试", flush=True)
                time.sleep(pause)
                continue
            if e.code == 422:
                raise
            time.sleep(5)
        except Exception as e:  # 网络抖动
            last_err = e
            time.sleep(5)
    raise RuntimeError(f"请求失败: {url} -> {last_err}")


def gh_search(query, per_page=30, sort="stars"):
    url = "https://api.github.com/search/repositories?" + urllib.parse.urlencode(
        {"q": query, "sort": sort, "order": "desc", "per_page": per_page}
    )
    data = json.loads(http_get(url, accept="application/vnd.github+json"))
    return data.get("items", [])


# --------------------------------------------------------------------------- Trending
ART_RE = re.compile(r'<article class="Box-row">(.*?)</article>', re.S)
NAME_RE = re.compile(r'<h2 class="h3 lh-condensed">\s*<a[^>]*href="/([^"]+)"')
DESC_RE = re.compile(r'<p class="col-9 color-fg-muted[^"]*">(.*?)</p>', re.S)
LANG_RE = re.compile(r'itemprop="programmingLanguage">([^<]+)<')
STARS_RE = re.compile(r'href="/[^"]+/stargazers"[^>]*>.*?</svg>\s*([\d,]+)', re.S)
TODAY_RE = re.compile(r'float-sm-right">.*?</svg>\s*([\d,]+)\s*stars?\s*(today|this week|this month)', re.S)


def _num(s):
    return int(s.replace(",", "").strip() or 0)


def _clean(s):
    return unescape(re.sub(r"<[^>]+>", "", s)).strip()


def fetch_trending(since):
    """抓 github.com/trending，返回 [{full_name, description, language, stars, delta}]。"""
    html = http_get(f"https://github.com/trending?since={since}")
    out = []
    for block in ART_RE.findall(html):
        m = NAME_RE.search(block)
        if not m:
            continue
        name = unescape(m.group(1)).strip()
        if name.count("/") != 1:
            continue
        desc = DESC_RE.search(block)
        lang = LANG_RE.search(block)
        stars = STARS_RE.search(block)
        delta = TODAY_RE.search(block)
        out.append(
            {
                "full_name": name,
                "description": _clean(desc.group(1)) if desc else "",
                "language": _clean(lang.group(1)) if lang else "",
                "stars": _num(stars.group(1)) if stars else 0,
                "delta": _num(delta.group(1)) if delta else 0,
            }
        )
    return out


# --------------------------------------------------------------------------- 数据整理
def slim(item):
    """搜索 API 的仓库对象 -> 我们存的精简结构。"""
    lic = item.get("license") or {}
    owner = item.get("owner") or {}
    return {
        "full_name": item["full_name"],
        "html_url": item.get("html_url") or f"https://github.com/{item['full_name']}",
        "description": (item.get("description") or "").strip(),
        "language": item.get("language") or "",
        "stars": item.get("stargazers_count") or 0,
        "forks": item.get("forks_count") or 0,
        "topics": item.get("topics") or [],
        "license": lic.get("spdx_id") or "",
        "default_branch": item.get("default_branch") or "main",
        "created_at": item.get("created_at") or "",
        "pushed_at": item.get("pushed_at") or "",
        "homepage": item.get("homepage") or "",
        "archived": bool(item.get("archived")),
        "owner": owner.get("login") or item["full_name"].split("/")[0],
        "avatar_url": owner.get("avatar_url") or "",
    }


def is_spam(repo):
    text = f"{repo['full_name']} {repo.get('description') or ''}"
    return bool(SPAM_RE.search(text))


def quality_ok(repo, require_code=False, min_stars=0, min_desc=MIN_DESC):
    """搜索结果去噪：描述太短/纯链接/垃圾词/已归档/没有代码的，一律不要。"""
    desc = (repo.get("description") or "").strip()
    if len(desc) < min_desc:
        return False
    if re.fullmatch(r"https?://\S+", desc):          # 描述只是一条链接
        return False
    if not re.search(r"[A-Za-z\u4e00-\u9fff]{3,}", desc):  # 至少有一小段文字
        return False
    if is_spam(repo) or repo.get("archived"):
        return False
    if repo.get("stars", 0) < min_stars:
        return False
    if require_code and not repo.get("language"):    # 没有语言 = 多半不是可复用的代码仓
        return False
    return True


def pick_special(items, domain, n=15):
    """专项榜单：去重 + 质量门槛 + 强关键词命中 + 排除资料合集，按 star 取前 n。"""
    out, seen = [], set()
    for r in sorted(items, key=lambda r: -r["stars"]):
        name = r["full_name"]
        if name in seen:
            continue
        if not quality_ok(r, require_code=True, min_stars=SPECIAL_MIN_STARS):
            continue
        if categories.strict_match(r, domain) is None:
            continue
        if categories.classify(r)[0] == "docs":
            continue
        seen.add(name)
        out.append(r)
        if len(out) >= n:
            break
    return out


def enrich(names, meta):
    """用 repo: 批量搜索补全 trending 抓到的仓库元数据。"""
    missing = [n for n in names if n not in meta]
    for i in range(0, len(missing), 20):
        batch = missing[i : i + 20]
        q = " ".join(f"repo:{n}" for n in batch)
        print(f"    补全元数据 {i + 1}-{i + len(batch)} / {len(missing)}", flush=True)
        for item in gh_search(q, per_page=len(batch)):
            meta[item["full_name"]] = slim(item)
    return meta


def days_between(d1, d2):
    return max(1, (datetime.strptime(d2, "%Y-%m-%d") - datetime.strptime(d1, "%Y-%m-%d")).days)


def age_days(created_at, today):
    try:
        d = created_at[:10]
        return days_between(d, today)
    except Exception:
        return 30


# --------------------------------------------------------------------------- 数据库
SCHEMA = """
CREATE TABLE IF NOT EXISTS repos (
    full_name TEXT PRIMARY KEY,
    html_url TEXT, description TEXT, language TEXT, topics TEXT, license TEXT,
    default_branch TEXT, created_at TEXT, pushed_at TEXT, homepage TEXT,
    stars INTEGER, forks INTEGER, archived INTEGER,
    owner TEXT, avatar_url TEXT, logo_url TEXT, logo_checked TEXT,
    first_seen TEXT, last_seen TEXT
);
CREATE TABLE IF NOT EXISTS appearances (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL, list TEXT NOT NULL, rank INTEGER,
    full_name TEXT NOT NULL, stars INTEGER, delta INTEGER, rate REAL,
    window INTEGER, source TEXT,
    UNIQUE(date, list, full_name)
);
CREATE TABLE IF NOT EXISTS runs (
    date TEXT PRIMARY KEY, generated_at TEXT, summary TEXT
);
"""

# 老库补列：CREATE TABLE IF NOT EXISTS 不会给已存在的表加字段
EXTRA_COLUMNS = {
    "owner": "TEXT", "avatar_url": "TEXT", "logo_url": "TEXT", "logo_checked": "TEXT",
    "zh_desc": "TEXT", "zh_summary": "TEXT", "zh_source": "TEXT", "zh_checked": "TEXT",
    "zh_topics": "TEXT",
}

# 话题标签只查表、不机翻：机翻会把 rust 译成「生锈」、python 译成「蟒蛇」、java 译成「爪哇」。
# 表里没有的标签都是技术名词/标识符，保持原样。
TOPIC_GLOSSARY = {
    # 清单与资料
    "awesome": "精选", "awesome-list": "精选清单", "curated-list": "精选清单",
    "list": "列表", "lists": "列表", "resources": "资源", "resource": "资源",
    "books": "书籍", "book": "书籍", "tutorial": "教程", "tutorials": "教程",
    "tutorial-code": "教程代码", "course": "课程", "curriculum": "课程",
    "education": "教育", "learning": "学习", "learn-to-code": "学习编程",
    "roadmap": "路线图", "interview": "面试", "interview-questions": "面试题",
    "cheatsheet": "速查表", "guide": "指南", "documentation": "文档", "docs": "文档",
    "free": "免费", "open-source": "开源", "opensource": "开源", "public-apis": "公开 API",
    # AI
    "ai": "AI", "ai-agents": "AI 智能体", "ai-tools": "AI 工具", "agent": "智能体",
    "agents": "智能体", "agent-skills": "智能体技能", "agentic": "智能体",
    "llm": "大模型", "llms": "大模型", "llm-agent": "大模型智能体", "gpt": "GPT",
    "chatgpt": "ChatGPT", "claude": "Claude", "claude-code": "Claude Code",
    "openai": "OpenAI", "anthropic": "Anthropic", "mcp": "MCP", "rag": "检索增强生成",
    "machine-learning": "机器学习", "deep-learning": "深度学习", "neural-network": "神经网络",
    "transformers": "Transformer", "diffusion": "扩散模型", "computer-vision": "计算机视觉",
    "nlp": "自然语言处理", "ocr": "文字识别", "tts": "语音合成", "speech": "语音",
    "inference": "推理", "fine-tuning": "微调", "embeddings": "向量嵌入",
    "prompt": "提示词", "prompt-engineering": "提示词工程", "skills": "技能",
    # 无线与网络
    "wifi": "Wi-Fi", "wi-fi": "Wi-Fi", "wlan": "无线局域网", "openwrt": "OpenWrt",
    "router": "路由器", "routers": "路由器", "sdr": "软件无线电", "radio": "无线电",
    "bluetooth": "蓝牙", "ble": "低功耗蓝牙", "zigbee": "Zigbee", "lora": "LoRa",
    "esp32": "ESP32", "esp8266": "ESP8266", "esp32-s3": "ESP32-S3", "antenna": "天线",
    "networking": "网络", "network": "网络", "dns": "DNS", "vpn": "VPN", "proxy": "代理",
    "firewall": "防火墙", "http": "HTTP", "tcp": "TCP", "udp": "UDP", "ssh": "SSH",
    "homelab": "家庭机房", "self-hosted": "自建服务", "selfhosted": "自建服务",
    "raspberry-pi": "树莓派", "firmware": "固件", "embedded": "嵌入式", "iot": "物联网",
    "hardware": "硬件", "microcontroller": "微控制器", "sensor": "传感器",
    "home-automation": "家庭自动化", "smart-home": "智能家居",
    # 安全
    "security": "安全", "cybersecurity": "网络安全", "pentest": "渗透测试",
    "penetration-testing": "渗透测试", "red-team": "红队", "exploit": "漏洞利用",
    "reverse-engineering": "逆向工程", "malware": "恶意软件", "privacy": "隐私",
    "encryption": "加密", "cryptography": "密码学", "osint": "开源情报",
    "authentication": "身份认证", "vulnerability": "漏洞",
    # 开发
    "cli": "命令行工具", "terminal": "终端", "shell": "命令行", "bash": "Bash",
    "sdk": "开发套件", "api": "API", "api-client": "API 客户端", "library": "库",
    "framework": "框架", "toolkit": "工具包", "plugin": "插件", "extension": "扩展",
    "editor": "编辑器", "neovim": "Neovim", "vim": "Vim", "vscode": "VS Code",
    "ide": "集成开发环境", "git": "Git", "github": "GitHub", "debugging": "调试",
    "testing": "测试", "benchmark": "基准测试", "automation": "自动化",
    "devops": "DevOps", "ci-cd": "持续集成", "docker": "Docker", "kubernetes": "Kubernetes",
    "cloud": "云", "serverless": "无服务器", "backend": "后端", "frontend": "前端",
    "fullstack": "全栈", "web": "网页", "webapp": "网页应用", "mobile": "移动端",
    "desktop": "桌面端", "cross-platform": "跨平台", "electron": "Electron",
    "developer-tools": "开发者工具", "productivity": "效率工具", "workflow": "工作流",
    "markdown": "Markdown", "notes": "笔记", "note-taking": "笔记",
    # 语言与平台（专有名词，只统一写法）
    "python": "Python", "rust": "Rust", "go": "Go", "golang": "Go", "java": "Java",
    "javascript": "JavaScript", "typescript": "TypeScript", "c": "C", "cpp": "C++",
    "c-plus-plus": "C++", "csharp": "C#", "swift": "Swift", "kotlin": "Kotlin",
    "ruby": "Ruby", "php": "PHP", "zig": "Zig", "lua": "Lua", "html": "HTML",
    "css": "CSS", "react": "React", "vue": "Vue", "svelte": "Svelte", "angular": "Angular",
    "nextjs": "Next.js", "nodejs": "Node.js", "deno": "Deno", "wasm": "WebAssembly",
    "webassembly": "WebAssembly", "linux": "Linux", "windows": "Windows", "macos": "macOS",
    "android": "安卓", "ios": "iOS", "iphone": "iPhone", "ipad": "iPad",
    # 数据与媒体
    "database": "数据库", "sql": "SQL", "sqlite": "SQLite", "postgres": "PostgreSQL",
    "mysql": "MySQL", "redis": "Redis", "data": "数据", "dataset": "数据集",
    "data-science": "数据科学", "data-analysis": "数据分析", "visualization": "可视化",
    "game": "游戏", "games": "游戏", "gamedev": "游戏开发", "graphics": "图形",
    "3d": "3D", "audio": "音频", "video": "视频", "music": "音乐", "image": "图像",
    "image-processing": "图像处理", "design": "设计", "ui": "界面", "ux": "交互",
    "animation": "动画", "font": "字体", "emoji": "表情符号",
    # 其他常见词
    "community": "社区", "nonprofit": "非营利", "certification": "认证",
    "career": "职业发展", "jobs": "招聘", "hacktoberfest": "黑客啤酒节",
    "unicorn": "独角兽", "programming": "编程", "coding": "编程", "software": "软件",
    "development": "开发", "tool": "工具", "tools": "工具", "utility": "实用工具",
    "app": "应用", "apps": "应用", "startup": "创业", "business": "商业",
}


def db_connect():
    DATA_DIR.mkdir(exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    have = {r["name"] for r in conn.execute("PRAGMA table_info(repos)")}
    for col, typ in EXTRA_COLUMNS.items():
        if col not in have:
            conn.execute(f"ALTER TABLE repos ADD COLUMN {col} {typ}")
    conn.commit()
    return conn


def upsert_repo(conn, repo, today):
    conn.execute(
        """INSERT INTO repos (full_name, html_url, description, language, topics, license,
               default_branch, created_at, pushed_at, homepage, stars, forks, archived,
               owner, avatar_url, first_seen, last_seen)
           VALUES (:full_name,:html_url,:description,:language,:topics,:license,
               :default_branch,:created_at,:pushed_at,:homepage,:stars,:forks,:archived,
               :owner,:avatar_url,:today,:today)
           ON CONFLICT(full_name) DO UPDATE SET
               html_url=excluded.html_url, description=excluded.description,
               language=excluded.language, topics=excluded.topics, license=excluded.license,
               default_branch=excluded.default_branch, pushed_at=excluded.pushed_at,
               homepage=excluded.homepage, stars=excluded.stars, forks=excluded.forks,
               archived=excluded.archived, owner=excluded.owner,
               avatar_url=excluded.avatar_url, last_seen=excluded.last_seen""",
        {
            **repo,
            "topics": json.dumps(repo.get("topics") or [], ensure_ascii=False),
            "archived": int(repo.get("archived")),
            "owner": repo.get("owner") or repo["full_name"].split("/")[0],
            "avatar_url": repo.get("avatar_url") or "",
            "today": today,
        },
    )


def refresh_logos(conn, meta, today, force=False):
    """给还没找过 logo（或超过一周没查）的仓库，从 README 里找 logo。"""
    rows = conn.execute(
        "SELECT full_name, default_branch, logo_url, logo_checked, pushed_at FROM repos"
    ).fetchall()
    jobs = []
    for r in rows:
        if force:
            branch = (meta.get(r["full_name"]) or {}).get("default_branch") or r["default_branch"] or "main"
            jobs.append((r["full_name"], branch))
            continue
        checked = r["logo_checked"] or ""
        stale = True
        if checked:
            try:
                stale = (datetime.strptime(today, "%Y-%m-%d")
                         - datetime.strptime(checked, "%Y-%m-%d")).days >= LOGO_REFRESH_DAYS
            except ValueError:
                stale = True
        # 一周内查过就不查；找到过 logo 的，仓库没更新也不重查
        if checked and not stale:
            continue
        if r["logo_url"] and r["pushed_at"] and checked and r["pushed_at"][:10] <= checked:
            continue
        branch = (meta.get(r["full_name"]) or {}).get("default_branch") or r["default_branch"] or "main"
        jobs.append((r["full_name"], branch))
    if not jobs:
        print("    logo：无需要更新的仓库", flush=True)
        return 0
    print(f"    logo：检查 {len(jobs)} 个仓库的 README", flush=True)
    found = logos.find_logos(jobs)
    hits = 0
    for name, url in found.items():
        conn.execute(
            "UPDATE repos SET logo_url=?, logo_checked=? WHERE full_name=?",
            (url, today, name),
        )
        hits += 1 if url else 0
    conn.commit()
    print(f"    logo：{hits} 个仓库找到 logo 图片", flush=True)
    return hits


def refresh_translations(conn, today, force=False):
    """把英文简介和话题标签译成中文。原文没变就不会重复翻译；没配 key 也能用免 key 后端。"""
    rows = conn.execute(
        "SELECT full_name, description, topics, zh_desc, zh_source, zh_topics FROM repos"
    ).fetchall()

    descs, topics_of = {}, {}
    jobs = []
    for r in rows:
        desc = (r["description"] or "").strip()
        descs[r["full_name"]] = desc
        if desc and (force or not r["zh_desc"] or (r["zh_source"] or "") != desc):
            jobs.append((r["full_name"], desc))
        if not r["zh_topics"]:
            try:
                tps = json.loads(r["topics"] or "[]")
            except Exception:
                tps = []
            if tps:
                topics_of[r["full_name"]] = tps

    done = 0
    if jobs:
        backend = "LLM（" + translate.config()["model"] + "）" if translate.llm_enabled() else "免 key 翻译接口"
        print(f"    翻译简介：{len(jobs)} 个（后端：{backend}）", flush=True)
        got = translate.translate_descs(jobs)
        for name, res in got.items():
            conn.execute(
                """UPDATE repos SET zh_desc=?, zh_summary=?, zh_source=?, zh_checked=?
                   WHERE full_name=?""",
                (res["zh_desc"], res["zh_summary"], descs.get(name, ""), today, name),
            )
        conn.commit()
        done = len(got)
        print(f"    翻译简介：成功 {done} / {len(jobs)}", flush=True)

    if topics_of:
        # 只查术语表：机翻会把技术名词译坏（rust→生锈、python→蟒蛇）
        for name, tps in topics_of.items():
            zh = [TOPIC_GLOSSARY.get(t.lower(), t) for t in tps]
            conn.execute(
                "UPDATE repos SET zh_topics=? WHERE full_name=?",
                (json.dumps(zh, ensure_ascii=False), name),
            )
        conn.commit()
        known = sum(1 for name in topics_of for t in topics_of[name] if t.lower() in TOPIC_GLOSSARY)
        total = sum(len(v) for v in topics_of.values())
        print(f"    话题中文化：{len(topics_of)} 个仓库，{known}/{total} 个标签命中术语表"
              f"（其余保留原样，都是技术名词）", flush=True)
    return done


def record_list(conn, today, list_key, rows):
    conn.execute("DELETE FROM appearances WHERE date=? AND list=?", (today, list_key))
    for rank, row in enumerate(rows, 1):
        conn.execute(
            """INSERT OR REPLACE INTO appearances
               (date, list, rank, full_name, stars, delta, rate, window, source)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                today, list_key, rank, row["full_name"], row["stars"],
                row.get("delta"), row.get("rate"), row.get("window"), row.get("source", ""),
            ),
        )


# --------------------------------------------------------------------------- 导出
def export(conn, today, generated_at):
    repos = {}
    for r in conn.execute("SELECT * FROM repos"):
        d = dict(r)
        d["topics"] = json.loads(d.get("topics") or "[]")
        try:
            d["zh_topics"] = json.loads(d.get("zh_topics") or "[]")
        except Exception:
            d["zh_topics"] = []
        d["archived"] = bool(d.get("archived"))
        d["owner"] = d.get("owner") or d["full_name"].split("/")[0]
        # 老数据没有头像：avatars.githubusercontent.com/{owner} 直连图片，不用打 API、也没有重定向
        if not d.get("avatar_url"):
            d["avatar_url"] = f"https://avatars.githubusercontent.com/{d['owner']}"
        d["logo_url"] = d.get("logo_url") or ""
        key, name, kw = categories.classify(d)
        d["category"] = key
        d["category_name"] = name
        d["matched"] = kw
        d["appearances"] = []
        repos[d["full_name"]] = d

    for a in conn.execute("SELECT * FROM appearances ORDER BY date, list, rank"):
        repo = repos.get(a["full_name"])
        if repo is None:
            continue
        repo["appearances"].append(
            {
                "date": a["date"], "list": a["list"], "rank": a["rank"],
                "stars": a["stars"], "delta": a["delta"], "rate": a["rate"],
                "window": a["window"], "source": a["source"],
            }
        )

    def card(full_name, extra=None):
        d = repos[full_name]
        out = {k: d.get(k) for k in (
            "full_name", "html_url", "description", "language", "stars", "forks",
            "topics", "license", "default_branch", "created_at", "pushed_at",
            "homepage", "archived", "owner", "avatar_url", "logo_url",
            "zh_desc", "zh_summary", "zh_topics",
            "category", "category_name", "first_seen", "last_seen")}
        out["times_seen"] = len(d["appearances"])
        out["lists"] = sorted({a["list"] for a in d["appearances"]})
        if extra:
            out.update(extra)
        return out

    lists = {}
    for lk in ("top", "growth", "ai", "wifi"):
        rows = conn.execute(
            "SELECT * FROM appearances WHERE date=? AND list=? ORDER BY rank", (today, lk)
        ).fetchall()
        lists[lk] = [
            card(r["full_name"], {
                "rank": r["rank"], "delta": r["delta"], "rate": r["rate"],
                "window": r["window"], "source": r["source"],
            })
            for r in rows if r["full_name"] in repos
        ]

    counts = {}
    for d in repos.values():
        counts[d["category"]] = counts.get(d["category"], 0) + 1
    cat_meta = [
        {"key": k, "name": n, "count": counts.get(k, 0)}
        for k, n in categories.ALL if counts.get(k)
    ]

    history = {
        "generated_at": generated_at,
        "date": today,
        "total_repos": len(repos),
        "total_appearances": sum(len(d["appearances"]) for d in repos.values()),
        "dates": [r[0] for r in conn.execute("SELECT DISTINCT date FROM appearances ORDER BY date DESC")],
        "categories": cat_meta,
        "repos": sorted(repos.values(), key=lambda d: (-d["stars"], d["full_name"])),
    }
    latest = {
        "generated_at": generated_at,
        "date": today,
        "lists": lists,
        "categories": cat_meta,
        "has_token": bool(TOKEN),
    }

    DATA_DIR.mkdir(exist_ok=True)
    for name, payload in (("latest", latest), ("history", history)):
        text = json.dumps(payload, ensure_ascii=False, indent=1)
        (DATA_DIR / f"{name}.json").write_text(text, encoding="utf-8")
        (DATA_DIR / f"{name}.js").write_text(
            f"window.EYE_{name.upper()} = {text};\n", encoding="utf-8"
        )
    return latest, history


# --------------------------------------------------------------------------- 主流程
def main():
    ap = argparse.ArgumentParser(description="采集 GitHub 榜单并更新网页数据")
    ap.add_argument("--date", help="指定采集日期 YYYY-MM-DD（默认今天，本地时区）")
    ap.add_argument("--skip-trending", action="store_true", help="跳过 trending 抓取（离线调试用）")
    ap.add_argument("--no-export", action="store_true")
    ap.add_argument("--export-only", action="store_true",
                    help="不联网，只用已有数据库重新归类并导出网页数据（改完 categories.py 后用）")
    ap.add_argument("--no-logo", action="store_true", help="跳过 README logo 抓取")
    ap.add_argument("--force-logos", action="store_true",
                    help="忽略缓存，重新检查所有仓库的 logo（改过 logos.py 后用）")
    ap.add_argument("--logos-only", action="store_true",
                    help="不采集榜单，只给库里已有的仓库补 logo 并重新导出")
    ap.add_argument("--no-translate", action="store_true", help="跳过中文简介翻译")
    ap.add_argument("--force-translate", action="store_true",
                    help="忽略缓存，重新翻译所有仓库")
    ap.add_argument("--translate-only", action="store_true",
                    help="不采集榜单，只翻译库里已有的仓库并重新导出")
    args = ap.parse_args()

    if args.logos_only:
        conn = db_connect()
        day = conn.execute("SELECT MAX(date) FROM appearances").fetchone()[0] \
            or datetime.now().strftime("%Y-%m-%d")
        refresh_logos(conn, {}, day, force=args.force_logos)
        latest, history = export(conn, day, datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        conn.close()
        print(f"已更新 logo 并重新导出：仓库 {history['total_repos']} 个")
        return

    if args.translate_only:
        conn = db_connect()
        day = conn.execute("SELECT MAX(date) FROM appearances").fetchone()[0] \
            or datetime.now().strftime("%Y-%m-%d")
        refresh_translations(conn, day, force=args.force_translate)
        latest, history = export(conn, day, datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        conn.close()
        print(f"已更新翻译并重新导出：仓库 {history['total_repos']} 个")
        return

    if args.export_only:
        conn = db_connect()
        row = conn.execute("SELECT MAX(date) FROM appearances").fetchone()
        day = row[0] or datetime.now().strftime("%Y-%m-%d")
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        latest, history = export(conn, day, stamp)
        conn.close()
        print(f"已从数据库重新导出：日期 {day}，仓库 {history['total_repos']} 个，"
              f"上榜记录 {history['total_appearances']} 条")
        return

    today = args.date or datetime.now().strftime("%Y-%m-%d")
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{generated_at}] 采集日期 {today}  token={'有' if TOKEN else '无（限速模式）'}")

    meta = {}          # full_name -> 精简仓库信息
    growth = {}        # full_name -> 增长候选

    def note_growth(name, delta, window, source):
        if delta <= 0:
            return
        cur = growth.get(name)
        if cur is None or window < cur["window"]:
            growth[name] = {"delta": delta, "window": max(1, window), "source": source}

    # 1) 星标总榜
    print("  1/6 星标总榜 Top 20", flush=True)
    top_items = [slim(i) for i in gh_search("stars:>1", per_page=20)]
    for r in top_items:
        meta[r["full_name"]] = r

    # 2) Trending
    trending = {}
    if not args.skip_trending:
        print("  2/6 Trending 日/周/月", flush=True)
        for since, window in (("daily", 1), ("weekly", 7), ("monthly", 30)):
            try:
                rows = fetch_trending(since)
                trending[since] = rows
                print(f"    {since}: {len(rows)} 个", flush=True)
                for r in rows:
                    note_growth(r["full_name"], r["delta"], window, f"trending-{since}")
            except Exception as e:
                print(f"    {since} 失败: {e}", flush=True)
    else:
        print("  2/6 跳过 Trending", flush=True)

    # 3) 近 7 天新建高星仓（增长代理指标）
    print("  3/6 近 7 天新建高星仓", flush=True)
    d7 = (datetime.strptime(today, "%Y-%m-%d") - timedelta(days=7)).strftime("%Y-%m-%d")
    new_items = []
    try:
        new_items = [slim(i) for i in gh_search(f"created:>{d7} stars:>100", per_page=30)]
    except Exception as e:
        print(f"    失败: {e}", flush=True)
    dropped = 0
    for r in new_items:
        meta[r["full_name"]] = r
        # 新建仓代理指标最容易混进噪音：必须过质量门槛（描述够长、有代码、非垃圾）
        if not quality_ok(r, require_code=True):
            dropped += 1
            continue
        note_growth(r["full_name"], r["stars"], age_days(r["created_at"], today), "new-repo")
    if dropped:
        print(f"    新建仓过滤掉 {dropped} 个低质量仓库", flush=True)

    # 4) AI / WiFi 专项
    # 经验坑：GitHub 搜索里 OR 组内混用多词短语（如 "machine learning"）会整条返回 0 结果，
    # 所以 OR 组只用单个词，短语单独发一条查询。
    print("  4/6 AI 与 WiFi 专项", flush=True)
    d30 = (datetime.strptime(today, "%Y-%m-%d") - timedelta(days=30)).strftime("%Y-%m-%d")
    ai_raw, wifi_raw = [], []
    ai_queries = [
        f"(llm OR gpt OR agent OR rag OR diffusion) created:>{d30}",
        f"(transformer OR neural OR embedding OR multimodal OR finetune) created:>{d30}",
    ]
    for q in ai_queries:
        try:
            for i in gh_search(q, per_page=30):
                r = slim(i)
                meta[r["full_name"]] = r
                ai_raw.append(r)
        except Exception as e:
            print(f"    AI 查询失败: {e}", flush=True)
    wifi_queries = [
        # 不放 wireless：AirPlay、无线调试、无线打印这类仓库会大量误入
        f"(wifi OR 802.11 OR openwrt OR wlan) created:>{d30}",
        f"(bluetooth OR zigbee OR lora OR ble) created:>{d30}",
        # 单个词 wifi 匹配不到写作 "Wi-Fi" 的描述，单独补一条短语查询
        f'"wi-fi" created:>{d30}',
        # 不用裸 sdr：视频领域 SDR（标准动态范围）会大量误入
        f'"software defined radio" created:>{d30}',
    ]
    for q in wifi_queries:
        try:
            for i in gh_search(q, per_page=30):
                r = slim(i)
                meta[r["full_name"]] = r
                wifi_raw.append(r)
        except Exception as e:
            print(f"    WiFi 查询失败: {e}", flush=True)

    ai_items = pick_special(ai_raw, "ai", 15)
    wifi_items = pick_special(wifi_raw, "wifi", 15)
    print(f"    AI 候选 {len(ai_raw)} → 入选 {len(ai_items)}；"
          f"WiFi 候选 {len(wifi_raw)} → 入选 {len(wifi_items)}", flush=True)
    for label, items in (("AI", ai_items), ("WiFi", wifi_items)):
        if not items:
            print(f"    ⚠️ {label} 专项为空：多半是搜索接口限流或查询语法被改动，检查 data/collect.log", flush=True)

    # 5) 补全元数据 + 自建快照增量
    print("  5/6 补全元数据 & 计算快照增量", flush=True)
    names = set(meta) | set(growth)
    enrich(sorted(names), meta)

    conn = db_connect()
    prev = {}
    for r in conn.execute(
        """SELECT a.full_name, a.stars, a.date FROM appearances a
           JOIN (SELECT full_name, MAX(date) md FROM appearances WHERE date < ?
                 GROUP BY full_name) m
             ON a.full_name = m.full_name AND a.date = m.md""",
        (today,),
    ):
        prev[r["full_name"]] = (r["stars"], r["date"])
    snapshot_hits = 0
    for name, (pstars, pdate) in prev.items():
        if name in meta and meta[name]["stars"] > pstars:
            note_growth(name, meta[name]["stars"] - pstars, days_between(pdate, today), "snapshot")
            snapshot_hits += 1
    print(f"    历史快照可比对 {len(prev)} 个，其中 {snapshot_hits} 个有增长", flush=True)

    # 6) 组装增长榜
    rows = []
    for name, g in growth.items():
        r = meta.get(name)
        if not r or is_spam(r) or r.get("archived"):
            continue
        rate = round(g["delta"] / g["window"], 1)
        rows.append({**r, "delta": g["delta"], "window": g["window"],
                     "rate": rate, "source": g["source"]})
    growth_rows = sorted(rows, key=lambda r: (-r["rate"], -r["stars"]))[:20]

    # 只入库真正上榜的仓库，避免"被搜索到但没上榜"的仓库污染分类归档
    listed = {r["full_name"] for r in top_items + growth_rows + ai_items + wifi_items}
    for name in listed:
        if name in meta:
            upsert_repo(conn, meta[name], today)
    record_list(conn, today, "top", top_items)
    record_list(conn, today, "growth", growth_rows)
    record_list(conn, today, "ai", ai_items)
    record_list(conn, today, "wifi", wifi_items)
    # 清理从未上榜的历史残留（旧版本采集器留下的）
    stale = [r[0] for r in conn.execute(
        """SELECT full_name FROM repos WHERE full_name NOT IN
           (SELECT full_name FROM appearances)""")]
    for name in stale:
        conn.execute("DELETE FROM repos WHERE full_name=?", (name,))
    if stale:
        print(f"    清理未上榜的历史仓库 {len(stale)} 个", flush=True)

    # 给上榜仓库找 logo（读 raw.githubusercontent 的 README，不占 API 配额）
    if not args.no_logo:
        try:
            refresh_logos(conn, meta, today, force=args.force_logos)
        except Exception as e:
            print(f"    logo 抓取失败（不影响榜单）：{e}", flush=True)

    # 中文简介 + 一句话摘要（需要 LLM_API_KEY；没配就跳过，页面显示英文原文）
    if not args.no_translate:
        try:
            refresh_translations(conn, today, force=args.force_translate)
        except Exception as e:
            print(f"    翻译失败（不影响榜单）：{e}", flush=True)

    summary = {
        "top": len(top_items), "growth": len(growth_rows),
        "ai": len(ai_items), "wifi": len(wifi_items),
        "trending": {k: len(v) for k, v in trending.items()},
        "growth_sources": {s: sum(1 for r in growth_rows if r["source"] == s)
                           for s in {r["source"] for r in growth_rows}},
    }
    conn.execute(
        "INSERT OR REPLACE INTO runs (date, generated_at, summary) VALUES (?,?,?)",
        (today, generated_at, json.dumps(summary, ensure_ascii=False)),
    )
    conn.commit()

    print("  6/6 导出网页数据", flush=True)
    if not args.no_export:
        latest, history = export(conn, today, generated_at)
        print(f"    历史仓库 {history['total_repos']} 个 / 记录 {history['total_appearances']} 条")
    conn.close()
    print("完成：", json.dumps(summary, ensure_ascii=False))
    print(f"网页：{WEB_DIR / 'index.html'}")


if __name__ == "__main__":
    main()
