# 🔥 热点雷达

分类搜索全网热点的小项目：每小时自动抓取知乎热榜、B站热门、Google 新闻（中英文）、Hacker News、GitHub 新星，按科技 / 财经 / 娱乐 / 体育 / 国际 / 综合分类，提供网页搜索界面，并把新热点推送到 Discord。

- 网页：GitHub Pages 托管 `index.html`，读 `data/hot.json`
- 抓取：`fetch.py`（纯 Python 标准库，零依赖）
- 定时：GitHub Actions 每小时运行并提交数据
- 推送：仓库 Secrets 里配置 `DISCORD_WEBHOOK_URL` 后自动推送新热点

## 本地运行

```bash
python3 fetch.py                 # 抓数据到 data/hot.json
python3 -m http.server 8000      # 打开 http://localhost:8000 看界面
```

## 说明

只保存标题、链接与热度，版权归原平台。微博热搜与 Reddit 对机房 IP 返回 403，未接入。
