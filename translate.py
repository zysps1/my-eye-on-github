# -*- coding: utf-8 -*-
"""把英文简介和话题标签翻译成中文（纯标准库）。

后端按顺序尝试，用第一个可用的：
  1. LLM（OpenAI 兼容接口）：配了 LLM_API_KEY 就用，能同时产出「一句话中文摘要」；
  2. Google 翻译（免 key）：translate.googleapis.com 的 gtx 接口；
  3. MyMemory（免 key）：api.mymemory.translated.net，有每日额度。

没配 key 也能翻译，所以页面默认就是中文。翻译结果按「英文原文」缓存，原文不变不会重复翻译。
"""
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
UA = "my-eye-on-github/1.0 (daily repo radar)"
BROWSER_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

PROMPT = (
    "你是技术编辑。请把 GitHub 仓库的英文简介翻译成简体中文，并给出一句话中文摘要。\n"
    "要求：\n"
    "1. zh_desc 是简介的中文翻译，除 AI、Wi-Fi、LLM、API 这类常用缩写外，其余全部译成中文，"
    "专有名词（OpenWrt、ESP32、Rust）保留原文；\n"
    "2. zh_summary 是不超过 30 个字的一句话中文摘要，说清这个项目是干什么的；\n"
    "3. 只输出 JSON，不要解释。\n"
    '输出格式：{"zh_desc": "...", "zh_summary": "..."}'
)


def _load_dotenv():
    path = ROOT / ".env"
    if not path.exists():
        return
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
    except Exception:
        pass


_load_dotenv()


def config():
    return {
        "api_key": os.environ.get("LLM_API_KEY") or os.environ.get("OPENAI_API_KEY") or "",
        "base_url": (os.environ.get("LLM_BASE_URL") or os.environ.get("OPENAI_BASE_URL")
                     or "https://api.openai.com/v1").rstrip("/"),
        "model": os.environ.get("LLM_MODEL") or os.environ.get("OPENAI_MODEL") or "gpt-4o-mini",
    }


def llm_enabled():
    return bool(config()["api_key"])


# --------------------------------------------------------------------- 免 key 后端
def _gtx(text, target="zh-CN"):
    url = ("https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto"
           f"&tl={target}&dt=t&q=" + urllib.parse.quote(text))
    req = urllib.request.Request(url, headers={"User-Agent": BROWSER_UA})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8", "replace"))
    return "".join(seg[0] for seg in data[0] if seg and seg[0])


def _mymemory(text, target="zh-CN"):
    url = ("https://api.mymemory.translated.net/get?langpair=en|"
           + urllib.parse.quote(target) + "&q=" + urllib.parse.quote(text))
    req = urllib.request.Request(url, headers={"User-Agent": BROWSER_UA})
    with urllib.request.urlopen(req, timeout=25) as resp:
        data = json.loads(resp.read().decode("utf-8", "replace"))
    if data.get("quotaFinished"):
        raise RuntimeError("MyMemory 额度用完")
    return (data.get("responseData") or {}).get("translatedText") or ""


FREE_BACKENDS = (("google", _gtx), ("mymemory", _mymemory))


def translate_free(text, tries=2):
    """免 key 翻译单段文本。返回 (中文, 使用的后端) 或 (None, None)。"""
    text = (text or "").strip()
    if not text:
        return None, None
    last = None
    for name, fn in FREE_BACKENDS:
        for attempt in range(tries):
            try:
                out = (fn(text) or "").strip()
                if out and out.lower() != text.lower():
                    return out, name
                last = "空结果"
                break
            except Exception as e:
                last = f"{name}: {e}"
                time.sleep(1.2 * (attempt + 1))
    print(f"    免 key 翻译失败：{last}", flush=True)
    return None, None


# --------------------------------------------------------------------- LLM 后端
def _post(url, payload, api_key, timeout=45):
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": UA,
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def _parse(content):
    """模型可能包一层 ```json，取出其中的 JSON。"""
    text = (content or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I | re.S).strip()
    try:
        data = json.loads(text)
    except Exception:
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            return {"zh_desc": text[:300], "zh_summary": ""}
        try:
            data = json.loads(m.group(0))
        except Exception:
            return {"zh_desc": text[:300], "zh_summary": ""}
    return {
        "zh_desc": str(data.get("zh_desc") or "").strip(),
        "zh_summary": str(data.get("zh_summary") or "").strip(),
    }


def translate_llm(full_name, description, tries=2):
    """返回 {"zh_desc","zh_summary"}；失败返回 None。"""
    cfg = config()
    if not cfg["api_key"] or not (description or "").strip():
        return None
    payload = {
        "model": cfg["model"],
        "messages": [
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": f"仓库：{full_name}\n英文简介：{description}"},
        ],
        "temperature": 0.2,
        "max_tokens": 400,
    }
    url = f"{cfg['base_url']}/chat/completions"
    last = None
    for attempt in range(tries):
        try:
            data = _post(url, payload, cfg["api_key"])
            out = _parse(data["choices"][0]["message"]["content"])
            if out["zh_desc"]:
                return out
            last = "空结果"
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}"
            if e.code in (401, 403):
                break
            time.sleep(2 * (attempt + 1))
        except Exception as e:
            last = str(e)
            time.sleep(2 * (attempt + 1))
    print(f"    LLM 翻译失败 {full_name}: {last}", flush=True)
    return None


# --------------------------------------------------------------------- 对外接口
def _summary_from(zh_desc):
    """没有 LLM 时，用中文简介的第一句当摘要（截到 30 字）。"""
    first = re.split(r"[。！？!?\n]", zh_desc.strip())[0]
    first = first.strip(" ，,；;：:")
    return first[:30] + ("…" if len(first) > 30 else "")


def _mostly_chinese(text):
    """简介本来就是中文的，不用翻译。"""
    letters = re.findall(r"[A-Za-z\u4e00-\u9fff]", text)
    if not letters:
        return False
    cjk = sum(1 for ch in letters if "\u4e00" <= ch <= "\u9fff")
    return cjk / len(letters) > 0.4


def translate_desc(full_name, description):
    """返回 {"zh_desc","zh_summary","backend"}；失败返回 None。"""
    desc = (description or "").strip()
    if not desc:
        return None
    if _mostly_chinese(desc):
        return {"zh_desc": desc, "zh_summary": _summary_from(desc), "backend": "原文已是中文"}
    if llm_enabled():
        out = translate_llm(full_name, desc)
        if out:
            out["backend"] = "llm"
            return out
    zh, backend = translate_free(desc)
    if not zh:
        return None
    return {"zh_desc": zh, "zh_summary": _summary_from(zh), "backend": backend}


def translate_descs(jobs, workers=4):
    """jobs: [(full_name, description)]，返回 {full_name: {...}}（只含成功的）。"""
    out = {}
    if not jobs:
        return out
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(translate_desc, name, desc): name for name, desc in jobs}
        for fut, name in futures.items():
            try:
                res = fut.result()
            except Exception:
                res = None
            if res:
                out[name] = res
    return out


def translate_topics(topics):
    """把一批话题标签一次请求翻完。返回 {原文: 中文}；行数对不上就返回空 dict（调用方保留原文）。"""
    uniq = [t for t in dict.fromkeys(topics) if t]
    if not uniq:
        return {}
    zh, _ = translate_free("\n".join(uniq))
    if not zh:
        return {}
    parts = [p.strip() for p in zh.split("\n") if p.strip()]
    if len(parts) != len(uniq):
        return {}
    return dict(zip(uniq, parts))


if __name__ == "__main__":
    cfg = config()
    print("LLM:", "已配置" if cfg["api_key"] else "未配置（用免 key 后端）",
          "| base_url:", cfg["base_url"], "| model:", cfg["model"])
    print(translate_desc("openclaw/openclaw",
                         "The AI that really does things. Any OS. Any Platform."))
    print(translate_topics(["agent-skills", "awesome-list", "wifi"]))
