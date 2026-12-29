# -*- coding: utf-8 -*-
"""仓库自动归类规则。

规则按顺序匹配，命中第一条即为该仓库的主类别（所以越具体的类别越靠前）。
匹配文本 = 仓库全名 + 描述 + topics。规则改动后无需重新采集：
导出页面数据时会用最新规则对全部历史仓库重新归类。

注意：模式里可以用 ^ 开头做「全文共现」判断（classify 用 re.search 匹配整段文本），
例如要求 SDR 必须和 radio / rf / signal 等词同时出现，避免把视频领域的 SDR 误判成软件无线电。
"""
import re

# (key, 中文名, [正则...])
RULES = [
    ("wifi", "WiFi 与无线", [
        r"\bwi-?fi\b", r"802\.11", r"\bwlan\b", r"\bssid\b", r"openwrt", r"无线",
        r"software[- ]defined radio",
        r"(?s)^(?=.*\bsdr\b)(?=.*\b(radio|rf|signal|demodulat|receiver|transceiv|antenna|ham)\b)",
        r"\bble\b", r"bluetooth", r"\bzigbee\b", r"\blora(wan)?\b", r"deauth", r"wardriving",
        r"hostapd", r"\bwpa[23]?\b", r"supplicant", r"packet capture", r"gnuradio",
        r"gnu radio", r"mesh network", r"\b5g\b", r"\blte\b", r"\bmodem\b", r"\bantenna",
        r"\bspectrum\b", r"ham radio", r"radio frequency", r"\bwireless\b", r"\brf signal",
        r"esp-?now\b",
    ]),
    ("ai", "AI 与大模型", [
        r"\bai\b", r"\bllm\b", r"large language model", r"\bgpt\b", r"\bclaude\b",
        r"\bagent(s|ic)?\b", r"\btransformer\b", r"diffusion", r"\brag\b",
        r"machine learning", r"deep learning", r"neural net", r"\bml\b", r"\bnlp\b",
        r"computer vision", r"openai", r"anthropic", r"langchain", r"\bprompt",
        r"fine-?tun", r"embedding", r"\bmcp\b", r"model context protocol",
        r"\bcopilot\b", r"\bchatbot\b", r"\bwhisper\b", r"\btts\b",
        r"speech (recognition|synthesis)", r"\btensor", r"pytorch", r"tensorflow",
        r"\binference\b", r"text-to-(image|video|speech|3d)", r"\bocr\b",
        r"generative (model|ai|video|image)", r"\bmultimodal\b", r"\bworld model",
        r"\bimage generation\b", r"\bvideo generation\b", r"\bskill(s)? for\b",
    ]),
    ("docs", "学习与资料", [
        r"\bawesome\b", r"curated list", r"\blist of\b", r"collection of", r"\broadmap",
        r"cheat ?sheet", r"\binterview", r"\btutorial", r"\bcourse", r"\bbooks?\b",
        r"handbook", r"\blearn", r"\bstudy\b", r"\bresources?\b", r"\bfaq\b", r"\bhow ?to\b",
        r"\bcurated\b", r"\bpapers?\b", r"\bcurriculum\b",
    ]),
    ("security", "安全与渗透", [
        r"\bsecurity\b", r"pentest", r"penetration test", r"\bexploit", r"vulnerab",
        r"\bctf\b", r"malware", r"phishing", r"encryption", r"cryptograph", r"\bcrypto\b",
        r"\bfirewall\b", r"\bhack(ing|er|ers|s|ed)?\b", r"red team", r"forensic",
        r"\bosint\b", r"\bprivacy\b", r"\bkeylogger\b", r"reverse engineer", r"\bsandbox\b",
        r"zero[- ]day", r"\bspyware\b", r"\bransomware\b", r"\bauth(entication)?\b",
    ]),
    ("hardware", "硬件与物联网", [
        r"\besp(32|8266)\b", r"raspberry pi", r"\barduino\b", r"\bhardware\b", r"\brobot",
        r"\bdrone\b", r"3d print", r"firmware", r"\bpcb\b", r"\briscv\b", r"embedded",
        r"\biot\b", r"\bsensor", r"microcontroller", r"\bgpio\b", r"smart home",
        r"home assistant", r"homebridge", r"\bsbc\b", r"\bgps\b",
    ]),
    ("network", "网络与系统", [
        r"\bnetwork", r"\bproxy\b", r"\bvpn\b", r"\bdns\b", r"\bhttp\b", r"\btcp\b",
        r"\budp\b", r"\bquic\b", r"nginx", r"\bcaddy\b", r"\btunnel", r"\blinux\b",
        r"\bkernel\b", r"systemd", r"load balanc", r"\bgrpc\b", r"websocket",
        r"api gateway", r"\bbandwidth\b", r"\blatency\b", r"\bpacket\b", r"\brouting\b",
        r"\bmonitoring\b", r"\bobservability\b", r"\bserver\b", r"\bssh\b", r"\bnat\b",
    ]),
    ("media", "媒体与创作", [
        r"\bvideo", r"\baudio\b", r"\bmusic\b", r"\bimage", r"\bphoto", r"\bgame",
        r"\b3d\b", r"opengl", r"vulkan", r"webgl", r"\bshader", r"animation", r"\bsvg\b",
        r"\bcanvas\b", r"ffmpeg", r"streaming", r"podcast", r"motion design",
        r"graphic design", r"\bfilm\b", r"\bmovie\b", r"\bcinema", r"color grading",
        r"\bfont", r"\bemoji\b", r"\bgif\b", r"screen ?(record|cast)", r"\bsynth\b",
        r"\bdrawing\b", r"\bpixel\b", r"\brender", r"\bgraphics\b", r"\bcad\b",
    ]),
    ("devtools", "开发工具", [
        r"\bcli\b", r"\bterminal\b", r"\bshell\b", r"\beditor\b", r"\bide\b", r"vscode",
        r"neovim", r"\bvim\b", r"\bemacs\b", r"\bgit\b", r"debug", r"\blint", r"compiler",
        r"build tool", r"package manager", r"devops", r"ci/?cd\b", r"\bsdk\b",
        r"\bworkflow", r"automat", r"scrap", r"crawl", r"\bbrowser\b", r"headless",
        r"code review", r"\btui\b", r"terminal ui", r"\btesting\b", r"\btest framework\b",
        r"static analysis", r"\bbenchmark\b", r"\bprofil", r"\bshell script", r"\bplugin\b",
        r"\bextension\b", r"\bdotfiles\b",
    ]),
    ("data", "数据与数据库", [
        r"database", r"\bsql\b", r"postgres", r"mysql", r"sqlite", r"\bredis\b", r"mongodb",
        r"data (science|analysis|engineering|set|base)", r"pandas", r"\bspark\b", r"kafka",
        r"warehouse", r"lakehouse", r"\bcsv\b", r"parquet", r"vector (db|database|store)",
        r"\bchart", r"visuali[sz]ation", r"\bbi\b", r"\betl\b", r"\bjson\b",
    ]),
    ("backend", "后端与云原生", [
        r"docker", r"kubernetes", r"\bk8s\b", r"\bcloud\b", r"\baws\b", r"azure", r"\bgcp\b",
        r"serverless", r"microservice", r"backend", r"message broker", r"\bqueue\b",
        r"\bdeploy", r"infrastructure", r"terraform", r"self[- ]hosted", r"homelab",
        r"\bcontainer", r"\bhelm\b", r"\bansible\b", r"\bpaas\b", r"\bapi\b",
    ]),
    ("frontend", "前端与设计", [
        r"\breact\b", r"\bvue\b", r"svelte", r"angular", r"next\.?js", r"frontend",
        r"front-end", r"\bui\b", r"\bux\b", r"\bcss\b", r"tailwind", r"component",
        r"design system", r"web app", r"static site", r"\bhtml\b", r"chrome extension",
        r"browser extension", r"\bsass\b", r"\bweb3\b", r"\belectron\b", r"\btauri\b",
    ]),
    ("lang", "语言与框架", [
        r"\b(rust|python|golang|go|java|kotlin|swift|zig|javascript|typescript|c\+\+|ruby|php|elixir|haskell)"
        r" (library|framework|toolkit|sdk|compiler|runtime|ecosystem|binding)s?\b",
        r"programming language", r"\bcompiler\b", r"\binterpreter\b", r"\bframework\b",
        r"\bruntime\b", r"\bwasm\b", r"webassembly", r"functional programming",
        r"\bconcurrency\b", r"\btype system\b",
    ]),
    ("productivity", "效率与协作", [
        r"note[- ]?taking", r"\bnotebook\b", r"notes app", r"zettelkasten", r"second brain",
        r"knowledge base", r"markdown", r"\btodo\b", r"\btask", r"calendar", r"productiv",
        r"\bwiki\b", r"collaborat", r"\bchat\b", r"\bemail\b", r"\boffice\b",
        r"spreadsheet", r"\bpdf\b", r"document", r"bookmark", r"clipboard", r"launcher",
        r"window (manager|switcher)", r"\bstart menu\b", r"\bdesktop\b", r"file manager",
        r"\bsync\b", r"\bdashboard\b", r"\bcrm\b", r"\bkanban\b",
    ]),
]

FALLBACK = ("misc", "其他")

# 这些类别主要看「仓库名 + 描述」：topics 里塞关键词（xxx-tutorial、xxx-guide）是常见的
# SEO 手段，用它判类会把工具误判成资料合集。topics 只在关键词位于话题开头时才算数
# （awesome-list、tutorial-code 算；dailies-advanced-tutorial 不算）。
DESC_ONLY = {"docs"}


def _anchored(pattern):
    """给 topics 用的锚定版：关键词必须位于话题开头。带内联全局标志的模式不能包组，跳过。"""
    if pattern.startswith("(?s)") or pattern.startswith("(?i)"):
        return None
    try:
        return re.compile(r"(?:^|\s)(?:" + pattern + r")", re.I | re.S)
    except re.error:
        return None


COMPILED = [
    (
        key,
        name,
        [re.compile(p, re.I | re.S) for p in pats],
        [a for a in (_anchored(p) for p in pats) if a] if key in DESC_ONLY else [],
    )
    for key, name, pats in RULES
]
ALL = [(k, n) for k, n, _ in RULES] + [FALLBACK]


def classify(repo):
    """repo: dict(full_name, description, topics)。返回 (key, 中文名, 命中关键词)。"""
    main = " ".join([repo.get("full_name") or "", repo.get("description") or ""])
    topics = " ".join(str(t) for t in (repo.get("topics") or []))
    text = main + " " + topics
    for key, name, pats, anchored in COMPILED:
        if key in DESC_ONLY:
            for p in pats:
                m = p.search(main)
                if m:
                    return key, name, (m.group(0) or "").strip()[:40]
            for p in anchored:
                m = p.search(topics)
                if m:
                    return key, name, (m.group(0) or "").strip()[:40]
            continue
        for p in pats:
            m = p.search(text)
            if m:
                return key, name, (m.group(0) or "").strip()[:40]
    return FALLBACK[0], FALLBACK[1], ""


def category_list():
    return [{"key": k, "name": n} for k, n in ALL]


# --------------------------------------------------------------------------
# 严格判定：给「AI / WiFi 专项榜单」去噪用。
# 搜索接口会命中 README、topics、宽泛词（wireless、无线、agent……），
# 专项榜单只收「仓库名或描述里出现强关键词」的仓库，弱词一律不算。
# --------------------------------------------------------------------------
STRICT = {
    "wifi": [
        r"\bwi-?fi\b", r"802\.11", r"\bwlan\b", r"\bssid\b", r"openwrt",
        r"software[- ]defined radio", r"gnuradio", r"gnu radio", r"ham radio",
        r"radio frequency", r"\brf signal",
        r"(?s)^(?=.*\bsdr\b)(?=.*\b(radio|rf|signal|demodulat|receiver|transceiv|antenna|ham)\b)",
        # LoRA 是无线电协议；大模型微调里的 LoRA 不是。必须和无线电语境共现
        r"(?s)^(?=.*\blora\b)(?=.*\b(radio|rf|signal|transceiver|antenna|gateway|mesh|433|868|915|mhz|iot)\b)",
        r"\bbluetooth\b", r"\bble\b", r"\bzigbee\b", r"esp-?now\b",
        r"deauth", r"wardriving", r"hostapd", r"\bwpa[23]?\b", r"supplicant",
        r"mesh network", r"\blte\b", r"\b5g\b", r"\bmodem\b", r"\bantenna",
        r"wireless (network|hacking|attack|audit|survey|planning|sensing|security|protocol)",
    ],
    "ai": [
        r"\bai\b", r"\bllm\b", r"\bllms\b", r"large language model", r"\bgpt\b", r"\bclaude\b",
        r"\bagent(s|ic)?\b", r"\btransformer\b", r"diffusion", r"\brag\b",
        r"machine learning", r"deep learning", r"neural net", r"\bnlp\b",
        r"computer vision", r"openai", r"anthropic", r"langchain", r"\bmcp\b",
        r"model context protocol", r"\bcopilot\b", r"\bchatbot\b", r"\bwhisper\b",
        r"\btts\b", r"speech (recognition|synthesis)", r"\btensor", r"pytorch",
        r"tensorflow", r"\binference\b", r"text-to-(image|video|speech|3d)", r"\bocr\b",
        r"generative (model|ai|video|image)", r"\bmultimodal\b", r"\bworld model",
        r"\bimage generation\b", r"\bvideo generation\b", r"fine-?tun", r"embedding",
    ],
}

_STRICT_COMPILED = {
    k: [re.compile(p, re.I | re.S) for p in v] for k, v in STRICT.items()
}

# 强关键词必须出现在仓库名或描述开头：只在描述末尾提一句「支持 Wi-Fi」的不算这个领域的项目
HEAD_CHARS = 80


def strict_match(repo, key):
    """仓库名或描述开头是否有该领域的强关键词。返回命中词或 None。"""
    desc = (repo.get("description") or "")[:HEAD_CHARS]
    text = " ".join([repo.get("full_name") or "", desc])
    for p in _STRICT_COMPILED.get(key, []):
        m = p.search(text)
        if m:
            return (m.group(0) or "").strip()[:40]
    return None


if __name__ == "__main__":
    import json
    import sys

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        print(json.dumps(classify(json.loads(line)), ensure_ascii=False))
