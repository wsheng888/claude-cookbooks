# 打分网页：Mac mini 安装步骤

打分网页和答疑网页装在同一个普通用户 Ray Mini 里，用同一个 API key。Python、GitHub Desktop 和 Tailscale 都已经装好了，不用再装。两个网页可以同时开着：答疑网页用 8000，打分网页用 8001。

## 第一步：下载程序

1. 在 Mac mini 上切换到 Ray Mini，打开 GitHub Desktop。
2. 点菜单 File，再点 Clone Repository，选 wsheng888/claude-cookbooks，位置不用改，点 Clone。
3. 如果问这个 fork 打算怎么用，选 For my own purposes。
4. 点上面的 Current Branch，选 wsheng888/grading-agent。不换这个分支，就看不到打分程序。

## 第二步：安装，只做一次

新开一个终端窗口，一行一行运行：

```bash
cd ~/Documents/GitHub/claude-cookbooks/grading_agent
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

成功的标志：命令行最前面出现 (.venv)，最后没有 ERROR。

## 第三步：复制 API key，只做一次

```bash
cp ~/Documents/GitHub/mobile-robotics-ta/.env .env
```

成功的标志：没有任何提示。

## 第四步：启动

```bash
python app.py
```

用 Safari 打开 http://127.0.0.1:8001 。终端窗口不要关，一关网页就停了。要停下来，按 Control + C。

## 第五步：让 MacBook 也能打开，只做一次

1. 锁屏，用“切换用户”进管理员账户。不要退出 Ray Mini。
2. 确认 Tailscale 已经连上，再在终端运行：

```bash
/Applications/Tailscale.app/Contents/MacOS/Tailscale serve --bg --https=8443 8001
```

3. 它会显示一个网址，跟答疑网页的一样，只是最后多了 :8443。在 MacBook 上打开它。

Tailscale 的规则不用改：还是 MacBook 能连 Mac mini，Mac mini 连不到你别的设备。

## 第六步：试一次

先用编的答案试，不要用真的学生作业。

1. 填学期、课程和作业名字，点 Start。
2. 上传作业题目和标准答案，再选装学生作业的文件夹。
3. 点 Draft the rubric，检查题目、答案和分数。改过就点 Save rubric。
4. 点 Grade the class，等它批完。

成功的标志：下面出现 Class report，有平均分、曲线、每道题的情况和分析。

要改分，在 Students 表里点那个学生的 Report，改好分数点 Save，总分和排名会跟着重算。标着 Check by hand 的，是它没把握的，要自己看一下。

## 学生作业怎么放

- 全部放在一个文件夹里，每个学生一个 PDF 或一张照片。一个学生有几个文件，就给他建一个子文件夹。
- 从 Canvas 下载的压缩包，解压以后可以直接用。
- 每次作业，同一个学生要用同样的名字或代号，总排名才对得上。
- Word 文件要先存成 PDF。每个学生的文件加起来不要超过 20 MB。

## 以后每次用

```bash
cd ~/Documents/GitHub/claude-cookbooks/grading_agent
source .venv/bin/activate
python app.py
```

程序更新以后，先在 GitHub Desktop 里点 Fetch origin，再点 Pull origin，然后重新启动。

## 卡住了怎么办

- **No such file or directory：** 分支没有换对，回到第一步的第 4 点。
- **No module named：** 没有运行 source .venv/bin/activate，或者第二步没装完。
- **Address already in use：** 打分网页已经在另一个终端窗口里开着。
- **网页说 The program did not answer：** 终端里的程序停了，重新启动。
- **网页说 Add your ANTHROPIC_API_KEY：** 第三步没有做成。

## 用真的学生作业以前

- 先问学校 IT，能不能把学生作业交给 Claude API 处理。文件名只留在 Mac mini 上，但是作业页面会发出去，上面写的名字也会一起发出去。
- 先自己批 10 到 20 份，跟它的分数比一比。它给的都是草稿，最后由你决定。
- 作业和成绩存在 Ray Mini 的个人目录下的 grading-data 文件夹，不在 GitHub 的文件夹里。claude-cookbooks 是公开的仓库，作业和答案不要放进去。
- 网页没有登录这一步，只给自己用，不要公开。
