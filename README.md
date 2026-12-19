# 苦力怕.KULIPA · 个人手记

一个放在 GitHub Pages 上的静态个人站。外观走简洁克制的「纸感」风格，不追逐花哨，重点在**记录**与**阅读**。内容围绕一个 INTJ 如何记录**过去 / 当下 / 未来**，也收录日常思考，让他人读得进去、学得到东西。

整个站点是纯静态的：Markdown 写字，一条命令生成网页，再一键提交推送到 GitHub。没有数据库、没有前端框架、没有在线依赖。

## 目录结构

```
content/
  site.json          站点信息（名称、简介、关于页文案等）
  posts/*.md         文章正文（front matter + Markdown）
assets/              样式、脚本、字体、图片
kulipa/              内容模型、Markdown 渲染、页面渲染（Python）
build.py             生成静态网页到 dist/docs/
studio.py            本地写作台（浏览器里写字、预览、一键发布）
publish.py           安全的 Git 提交与推送
studio_ui/           写作台界面
dist/                构建产物
  docs/              网页本体（提交到仓库，供 GitHub Pages 从 /docs 直接访问）
```

## 快速开始：本地写作台（推荐）

只需要 Python 3（标准库，无需安装任何依赖）和 Git。

```powershell
python studio.py
```

它会启动一个只监听本机的写作台，并自动打开浏览器：**http://127.0.0.1:8788**

在写作台里你可以：

- 新建 / 编辑 / 删除文章，边写边预览；
- 调整站点信息（名称、简介、关于页文案）；
- 一键构建网页，预览最终效果；
- **按下「发布到 GitHub」，自动提交并推送。**

文字只保存在本机 `content/` 文件夹里。只有你主动点发布，才会执行 Git 提交和推送；不写令牌、不强制推送。

## 一键发布到 GitHub

**第一次使用**，在写作台的「连接仓库」里填写：

1. **仓库地址**，例如 `https://github.com/你的名字/仓库名.git`（不要在地址里写令牌）；
2. **分支**，默认 `main`；
3. **提交署名**和**邮箱**（用你在 GitHub 验证过的邮箱，否则推送可能失败）。

填好后连接。之后每次改完文字，点「发布到 GitHub」即可，它会自动：构建 → 提交 → 推送。仓库里的 `dist/docs/` 会同步更新，GitHub Pages 随即生效。

> 首次推送如果被拒绝，通常是 GitHub 登录没通过。在终端执行 `gh auth login`，或打开 Git Credential Manager 登录一次，再回来重试即可。

仓库里已经放了一个 GitHub Actions 工作流：每次推送到 `main`，都会自动构建 `dist/docs/` 并部署到 GitHub Pages。第一次需要到仓库的 **Settings → Pages** 把站点来源设为 **GitHub Actions**（或选 `/docs` 分支）即可。

## 不用写作台，用命令行

```powershell
python build.py                  # 生成到 dist/docs/
python build.py --site-url https://你的名字.github.io
python -m http.server 8787 --directory dist/docs   # 本地预览成品
```

构建成功后，把项目推送到仓库即可上线。

## 内容怎么写

每篇文章是一个 Markdown 文件，开头有 front matter。最小可用的一篇：

```markdown
---
title: "文章标题"
slug: my-first-post
column: notes            # notes（手记）或 intj（INTJ 档案）
axis: ""                 # intj 栏目必须选 past / present / future
date: "2026-12-19"
tags: ["思考", "记录"]
summary: "一句话摘要，用于列表与搜索。"
takeaway: "一句话收获，让读者快速抓住重点。"
status: published        # draft（草稿，不公开）或 published
featured: false
sample: false
---

正文，支持标题、列表、引用、加粗、代码块等常见 Markdown。
```

约定：

- **文件名**即文章的稳定链接，`slug` 要和文件名一致；
- **intj 栏目**必须选择 `past`（过去）、`present`（当下）或 `future`（未来）之一；
- **草稿**（`status: draft`）不会出现在网站、搜索和 RSS 里。

## 站点设置

`content/site.json` 控制首页、关于页和站点信息。常见的可改项：

- `name` / `latin` / `kicker`：站点名称与副标题；
- `heroLines` / `heroIntro` / `heroAside` / `heroNote`：首页文案；
- `aboutTitle` / `aboutIntro` / `aboutParagraphs`：关于页内容；
- `siteUrl`：站点完整网址，填好后会自动生成 sitemap 与 robots；
- `repository` / `branch`：连接仓库时会自动写入。

## 阅读体验

- **电脑端 / 手机端**均适配，窄屏自动转为单栏阅读；
- **专注阅读模式**：进入后隐藏侧栏与多余装饰，只留正文，附阅读进度与「合上这篇」；
- **护眼主题**：纸白 / 护眼 / 夜墨三种配色，一键切换并记住你的选择；
- **字号与外观**：阅读工具栏里的 `Aa` 可调整字号与行距。

## 说明

仓库里包含少量示例文章（`sample: true`），供你参考格式，可自行改写或删除。把 `content/site.json` 的 `showSampleNotice` 设为 `false` 可关闭示例提示。
