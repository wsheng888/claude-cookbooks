# 评审网页：Mac mini 安装步骤

这个网页检查论文、proposal 和学位论文。它跟打分网页在 GitHub 的同一个仓库、同一个分支里，也装在 Ray Mini 这个用户里，用同一个 API key。三个网页可以同时开着：答疑用 8000，打分用 8001，评审用 8002。

## 第一步：下载程序

在 Mac mini 上切换到 Ray Mini，打开 GitHub Desktop。

- **已经下载过 claude-cookbooks：** 点 Fetch origin，再点 Pull origin。
- **还没下载过：** 点菜单 File，再点 Clone Repository，选 wsheng888/claude-cookbooks，点 Clone。如果问这个 fork 打算怎么用，选 For my own purposes。

然后看上面的 Current Branch，要是 wsheng888/grading-agent。不是的话就换成它。

## 第二步：安装，只做一次

新开一个终端窗口，一行一行运行：

```bash
cd ~/Documents/GitHub/claude-cookbooks/review_agent
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp ~/Documents/GitHub/mobile-robotics-ta/.env .env
```

成功的标志：命令行最前面出现 (.venv)，最后没有 ERROR。

## 第三步：启动

```bash
python app.py
```

用 Safari 打开 http://127.0.0.1:8002 。终端窗口不要关，一关网页就停了。要停下来，按 Control + C。

## 第四步：让 MacBook 也能打开，只做一次

1. 锁屏，用“切换用户”进管理员账户。不要退出 Ray Mini。
2. 确认 Tailscale 已经连上，再在终端运行：

```bash
/Applications/Tailscale.app/Contents/MacOS/Tailscale serve --bg --https=8444 8002
```

它会显示一个网址，跟答疑网页的一样，只是最后多了 :8444。在 MacBook 上打开它。

## 怎么用

1. **新建：** 选类型（Paper、Proposal 或 Thesis），填名字，再填投到哪里，比如 IROS 2027。
2. **放要求：** 贴征集书或投稿要求的网址，点 Add。打不开或者要登录的页面，就存成 PDF 传上去。
3. **做清单：** 点 Make the checklist。检查一遍，可以改、可以删，也可以自己加，改完点 Save checklist。
4. **传稿子：** 最好把 Overleaf 的 zip 和 PDF 一起传。只传 Word 或者只传 PDF 也行。
5. **评审：** 点 Review version 1。要等几分钟，可以先关掉网页，但是终端不要关。
6. **改稿：** 照着 Changes 里的查找和替换，自己到 Overleaf 里改，改好一条勾一条。它不会动你的稿子。
7. **下一版：** 改完再传一次。它会告诉你上一版的问题哪些改好了，哪些还没有。

## 以后每次用

```bash
cd ~/Documents/GitHub/claude-cookbooks/review_agent
source .venv/bin/activate
python app.py
```

## 卡住了怎么办

- **No such file or directory：** 分支没有换对，或者还没有 Pull，回到第一步。
- **No module named：** 没有运行 source .venv/bin/activate，或者第二步没装完。
- **Address already in use：** 评审网页已经在另一个终端窗口里开着。
- **网页说 Part of the review is missing：** 点 Finish the review，它只补没做完的部分。
- **网页说 Web search is off：** 到 platform.claude.com/settings/capabilities 打开 web search，再点 Finish the review。
- **网页说 Add your ANTHROPIC_API_KEY：** 第二步最后一行没有做成。

## 要注意的事

- 只传自己的稿子，或者学生同意传的稿子。别人请你评审的论文和 proposal 不要传，NSF 和很多会议不允许。
- 先看一下会议、NSF 和学校对用 AI 工具有什么规定，有的要求写明。
- 它会上网查最接近的论文，打开来读，再顺着往下找。每条参考文献都会到 Crossref 或 arXiv 核对。但是可能有漏的，新不新，自己也要再查一下。
- 查文献这一步最贵，花到大约 4 美元就会让它收尾。上限写在 review.py 最前面。
- 上网查的时候，要求它只用一般的主题词，不用稿子的题目、原句和结果。
- 模拟评审不代表真的结果。
- 每次评审的估计费用显示在网页上，准确的数字在 platform.claude.com 的 Usage 或 Cost 页面。
- 稿子和结果存在 Ray Mini 的个人目录下的 review-data 文件夹，不在 GitHub 的文件夹里。
- 网页没有登录这一步，只给自己用，不要公开。学生的稿子由你来传。
