# -*- coding: utf-8 -*-
"""从仓库 README 里找「典型 logo」图片。

做法：直接读 raw.githubusercontent.com 上的 README（不走 API，不占 60 次/小时的 core 配额），
解析出 Markdown / HTML 里的图片，然后层层过滤：

1. 只看 README 开头一段（logo 基本都在最前面）；
2. 剔除徽章（shields.io、CI 状态、下载量、社交按钮……）；
3. 只认 alt 或文件名里带 logo / icon / brand 的图；
4. 剔除「赞助商 / 合作伙伴 / 支持的第三方」这类上下文里的图——那不是项目自己的 logo。

找不到就返回空，前端会回退到组织头像，再不行用字母块。
"""
import re
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

UA = "my-eye-on-github/1.0 (daily repo radar)"
RAW = "https://raw.githubusercontent.com/{repo}/{branch}/{path}"
README_NAMES = ("README.md", "readme.md", "Readme.md", "README.MD", "README.rst", "README")

LOGO_WINDOW = 4000  # 只在 README 开头这么多字符里找

BADGE_HOST = re.compile(
    r"shields\.io|badge\.fury\.io|badgen\.net|flat\.badgen|forthebadge|travis-ci|circleci|"
    r"codecov|coveralls|appveyor|gitpod\.io|opencollective|buymeacoffee|patreon|"
    r"discordapp|discord\.com|slack\.com|twitter\.com|x\.com|sonarcloud|snyk\.io|"
    r"dependabot|codeclimate|david-dm|nodei\.co|visitor-badge|hits\.dwyl|"
    r"actions/workflows|img\.youtube|youtu\.be|badge",
    re.I,
)
BADGE_WORD = re.compile(
    r"badge|shield|license|build|coverage|version|downloads?|stars?|status|"
    r"\bci\b|pypi|npm|crate|discord|slack|twitter|follow|donate|sponsor|contributors?|"
    r"gitter|visitor|hits|chat|logo-?badge",
    re.I,
)
LOGO_WORD = re.compile(r"\b(?:logos?|icons?|brand|wordmark)\b", re.I)
# 驼峰写法（myLogo.svg、appIcon.png）要区分大小写，否则会把 silicon 里的 icon 误判
LOGO_CAMEL = re.compile(r"(?<=[a-z0-9])(?:Logo|Icon|Brand|Wordmark)")
IMG_EXT = re.compile(r"\.(png|jpe?g|gif|webp|svg|avif)(\?.*)?$", re.I)

# 上下文里出现这些词，说明这张图多半是赞助商 / 第三方标识，不是项目自己的 logo
CONTEXT_BAD = re.compile(
    r"sponsor|sponsored|supported (?:agents|tools|platforms|models|by)|works with|"
    r"compatible with|integrat|powered by|built with|made with|thanks|backer|patron|"
    r"partner|client|customer|used by|featured in|trusted by|"
    r"our (?:sponsors|partners|clients|customers)|支持的|赞助|合作伙伴|客户",
    re.I,
)
CONTEXT_SPAN = 400  # 前后各看这么多字符
# 个人赞助链接（github.com/sponsors/xxx）不是赞助商 logo，去掉再判断上下文
SPONSOR_LINK = re.compile(r"https?://(?:www\.)?github\.com/sponsors/\S+", re.I)

MD_IMG = re.compile(r"!\[([^\]]*)\]\(\s*<?([^)\s>]+)>?(?:\s+[\"'][^\"']*[\"'])?\s*\)")
HTML_TAG = re.compile(r"<img\b[^>]*>", re.I)
ATTR = re.compile(r"(\w[\w-]*)\s*=\s*[\"']([^\"']*)[\"']", re.I)


def _fetch(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def read_readme(repo, branch):
    """返回 README 文本；都没有就返回空串。"""
    for name in README_NAMES:
        url = RAW.format(repo=repo, branch=branch, path=name)
        try:
            return _fetch(url)
        except urllib.error.HTTPError as e:
            if e.code in (404, 403):
                continue
            return ""
        except Exception:
            return ""
    return ""


def _candidates(text):
    """从 README 文本里抽出 (alt, src, 位置)。"""
    out = []
    for m in MD_IMG.finditer(text):
        out.append((m.group(1), m.group(2), m.start()))
    for tag in HTML_TAG.finditer(text):
        attrs = dict((k.lower(), v) for k, v in ATTR.findall(tag.group(0)))
        if attrs.get("src"):
            out.append((attrs.get("alt", ""), attrs["src"], tag.start()))
    return out


def _resolve(src, repo, branch):
    src = src.strip()
    if not src or src.startswith("data:") or src.startswith("#"):
        return None
    if src.startswith("//"):
        src = "https:" + src
    if src.startswith("http://") or src.startswith("https://"):
        m = re.match(r"https?://github\.com/([^/]+/[^/]+)/(?:blob|raw)/([^/]+)/(.*)$", src)
        if m:
            return RAW.format(repo=m.group(1), branch=m.group(2), path=m.group(3))
        return src
    path = src.split("#")[0].lstrip("./").lstrip("/")
    if path.startswith(".."):
        return None
    return RAW.format(repo=repo, branch=branch, path=path)


def pick_logo(text, repo, branch):
    """从 README 文本里挑一个最像项目 logo 的图片地址，没有就返回空串。"""
    best = None
    for alt, src, pos in _candidates(text):
        if pos > LOGO_WINDOW:
            continue
        url = _resolve(src, repo, branch)
        if not url or not IMG_EXT.search(url):
            continue
        if BADGE_HOST.search(url) or BADGE_WORD.search(url):
            continue
        haystack = f"{alt} {src}"
        if BADGE_WORD.search(haystack):
            continue
        if not (LOGO_WORD.search(haystack) or LOGO_CAMEL.search(haystack)):
            continue
        window = text[max(0, pos - CONTEXT_SPAN): pos + CONTEXT_SPAN]
        if CONTEXT_BAD.search(SPONSOR_LINK.sub(" ", window)):
            continue
        score = 3 if re.search(r"\blogos?\b", alt, re.I) else \
            2 if re.search(r"\blogos?\b", src, re.I) else 1
        if best is None or score > best[0]:
            best = (score, url)
    return best[1] if best else ""


def find_logo(repo, branch):
    """repo: full_name；branch: 默认分支。返回图片 URL 或空串。"""
    try:
        text = read_readme(repo, branch)
    except Exception:
        return ""
    if not text:
        return ""
    try:
        return pick_logo(text, repo, branch)
    except Exception:
        return ""


def find_logos(jobs, workers=6):
    """并发取一批 logo。jobs: [(full_name, branch)]，返回 {full_name: url}。"""
    out = {}
    if not jobs:
        return out
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(find_logo, name, branch): name for name, branch in jobs}
        for fut, name in futures.items():
            try:
                out[name] = fut.result()
            except Exception:
                out[name] = ""
    return out


if __name__ == "__main__":
    import sys

    for arg in sys.argv[1:]:
        repo, _, branch = arg.partition("@")
        print(repo, "->", find_logo(repo, branch or "main"))
