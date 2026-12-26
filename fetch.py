#!/usr/bin/env python3
"""热点雷达：抓取各平台榜单，分类后写入 data/hot.json，并把新热点推到 Discord。

数据源（免 key）：知乎热榜、B站热门、Google 新闻中英文、Hacker News、GitHub 新星。
只用 Python 标准库。环境变量 DISCORD_WEBHOOK_URL 可选，不填则只更新数据不推送。
"""
import hashlib
import json
import os
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

WEBHOOK = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
DATA_FILE = os.path.join(os.path.dirname(__file__), "data", "hot.json")
SEEN_FILE = os.path.join(os.path.dirname(__file__), "data", "seen.json")

# 分类关键词：标题命中即打标签（可多标签），都没命中归「综合」
CATEGORY_KEYWORDS = {
    "科技": ["ai", "人工智能", "芯片", "gpt", "模型", "机器人", "spacex", "苹果", "华为", "小米", "手机", "软件", "开源", "github", "算法", "新能源车", "电动车"],
    "财经": ["股市", "a股", "美债", "美联储", "降息", "加息", "房价", "经济", "gdp", "通胀", "黄金", "比特币", "加密货币", "财报", "上市"],
    "娱乐": ["电影", "电视剧", "综艺", "明星", "演唱会", "票房", "动漫", "游戏", "电竞", "复仇者", "短片"],
    "体育": ["nba", "足球", "世界杯", "奥运", "冠军", "联赛", "湖人", "勇士", "乒乓", "网球"],
    "国际": ["美国", "俄罗斯", "乌克兰", "以色列", "伊朗", "特朗普", "欧盟", "日本", "韩国", "导弹", "战争"],
}


def categorize(title):
    t = title.lower()
    cats = [c for c, kws in CATEGORY_KEYWORDS.items() if any(k in t for k in kws)]
    return cats or ["综合"]


def http_get(url, headers=None, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (hot-radar/1.0)", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def item(source, title, url, heat=""):
    cats = categorize(title)
    if cats == ["综合"] and source in ("Hacker News", "GitHub新星"):
        cats = ["科技"]
    return {"source": source, "title": title.strip(), "url": url, "heat": heat,
            "categories": cats}


def fetch_zhihu():
    data = json.loads(http_get("https://api.zhihu.com/topstory/hot-lists/total?limit=30"))
    out = []
    for e in data.get("data", []):
        t = e.get("target", {})
        if t.get("title") and t.get("id"):
            # 知乎原文常需登录，链接到标题搜索结果，免登录能看相关报道
            url = "https://www.bing.com/search?q=" + urllib.parse.quote(t["title"])
            out.append(item("知乎热榜", t["title"], url, e.get("detail_text", "")))
    return out


def fetch_bilibili():
    data = json.loads(http_get("https://api.bilibili.com/x/web-interface/popular?ps=30&pn=1"))
    return [item("B站热门", v.get("title", ""), f"https://www.bilibili.com/video/{v.get('bvid','')}",
                 f"{v.get('stat',{}).get('view',0)//10000}万播放")
            for v in data.get("data", {}).get("list", [])]


def fetch_rss(url, name):
    # 用直达原文的 RSS（Google 新闻的链接是编码跳转，打开体验差）
    root = ET.fromstring(http_get(url))
    out = []
    for e in root.iter("item"):
        title, link = (e.findtext("title") or "").strip(), (e.findtext("link") or "").strip()
        if title and link:
            out.append(item(name, title, link.replace("/trad?", "/simp?")))
    return out


def fetch_hn():
    data = json.loads(http_get("https://hn.algolia.com/api/v1/search?tags=front_page&hitsPerPage=30"))
    return [item("Hacker News", h.get("title") or "",
                 h.get("url") or f"https://news.ycombinator.com/item?id={h.get('objectID')}",
                 f"{h.get('points',0)}分") for h in data.get("hits", [])]


def fetch_github():
    since = (datetime.now(timezone.utc) - timedelta(days=2)).strftime("%Y-%m-%d")
    url = "https://api.github.com/search/repositories?" + urllib.parse.urlencode(
        {"q": f"created:>{since} stars:>100", "sort": "stars", "order": "desc", "per_page": 20})
    data = json.loads(http_get(url, {"Accept": "application/vnd.github+json"}))
    return [item("GitHub新星", f"{r['full_name']} — {(r.get('description') or '')[:80]}",
                 r["html_url"], f"★{r.get('stargazers_count',0)}") for r in data.get("items", [])]


SOURCES = [("知乎热榜", fetch_zhihu), ("B站热门", fetch_bilibili),
           ("BBC中文", lambda: fetch_rss("https://feeds.bbci.co.uk/zhongwen/simp/rss.xml", "BBC中文")),
           ("IT之家", lambda: fetch_rss("https://www.ithome.com/rss/", "IT之家")),
           ("BBC News", lambda: fetch_rss("https://feeds.bbci.co.uk/news/rss.xml", "BBC News")),
           ("Hacker News", fetch_hn), ("GitHub新星", fetch_github)]


def push_discord(items):
    if not WEBHOOK or not items:
        return
    now = datetime.now().strftime("%m-%d %H:%M")
    lines = [f"🔥 热点雷达新上榜（{now}）"]
    for i, it in enumerate(items[:15], 1):
        heat = f"（{it['heat']}）" if it["heat"] else ""
        lines.append(f"{i}. [{'/'.join(it['categories'])}] {it['title']}{heat}\n{it['url']}")
    text = "\n".join(lines)
    for i in range(0, len(text), 1900):
        req = urllib.request.Request(WEBHOOK, data=json.dumps({"content": text[i:i+1900]}).encode(),
                                     headers={"Content-Type": "application/json",
                                              "User-Agent": "hot-radar/1.0 (+https://github.com)"})
        try:
            urllib.request.urlopen(req, timeout=20)
        except Exception as e:
            print(f"Discord 推送失败: {e}", file=sys.stderr)
            return
        time.sleep(0.5)


def main():
    all_items, seen_titles = [], set()
    for name, fetch in SOURCES:
        try:
            items = fetch()
        except Exception as e:
            print(f"[{name}] 拉取失败: {e}", file=sys.stderr)
            continue
        for it in items[:15]:
            if it["title"] and it["title"] not in seen_titles:
                seen_titles.add(it["title"])
                all_items.append(it)
        print(f"[{name}] {len(items)} 条")
    payload = {"updated_at": datetime.now(timezone.utc).isoformat(), "items": all_items}
    os.makedirs(os.path.dirname(DATA_FILE), exist_ok=True)
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
    # 只推没推过的新热点
    try:
        seen = set(json.load(open(SEEN_FILE)))
    except Exception:
        seen = set()
    fresh = []
    for it in all_items:
        iid = hashlib.sha256((it["source"] + it["title"]).encode()).hexdigest()[:16]
        if iid not in seen:
            seen.add(iid)
            fresh.append(it)
    with open(SEEN_FILE, "w") as f:
        json.dump(sorted(seen)[-10000:], f)
    push_discord(fresh)
    print(f"共 {len(all_items)} 条，新热点 {len(fresh)} 条")


if __name__ == "__main__":
    main()
