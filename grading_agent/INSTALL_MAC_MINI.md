# 出题和打分网页：Mac mini 部署步骤

一个网页，两部分：Write 出题，Grade 打分。它跟评审网页在 GitHub 的同一个仓库里，也装在 Ray Mini 这个用户里，用同一个 API key。Python、GitHub Desktop 和 Tailscale 都已经装好了，不用再装。三个网页可以同时开着：答疑用 8000，出题和打分用 8001，评审用 8002。

## 第一步：更新程序

claude-cookbooks 已经下载过了，但是出题部分是后来加的，一定要先更新。

1. 在 Mac mini 上切换到 Ray Mini，打开 GitHub Desktop。
2. 看左上角的 Current Repository，要是 claude-cookbooks。不是的话就点它，换过来。
3. 看上面的 Current Branch，要是 wsheng888/grading-agent。
4. 点 Fetch origin。它变成 Pull origin 以后，再点一次。

成功的标志：按钮又变回 Fetch origin，没有报错。

## 第二步：安装，只做一次

新开一个终端窗口，一行一行运行：

```bash
cd ~/Documents/GitHub/claude-cookbooks/grading_agent
ls
```

成功的标志：能看到 write.js 和 app.py。看不到 write.js，就是第一步没有更新到。

```bash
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

终端显示 Open http://127.0.0.1:8001 以后，用 Safari 打开 http://127.0.0.1:8001 。终端窗口不要关，一关网页就停了。要停下来，按 Control + C。

成功的标志：网页最上面有 Write 和 Grade 两个标签。

## 第五步：让 MacBook 也能打开，只做一次

1. 按 Control + Command + Q 锁屏，点“切换用户”，进管理员账户。不要退出 Ray Mini。
2. 打开 Tailscale。如果显示 Reconnect，就点它，等它变成 Connected。
3. 在终端运行下面这一行。最后的 8001 不要漏掉，前面有一个空格：

```bash
/Applications/Tailscale.app/Contents/MacOS/Tailscale serve --bg --https=8443 8001
```

成功的标志：出现 Available within your tailnet，下面有一个网址，最后是 :8443。

在 MacBook 上打开这个网址。它跟答疑网页的网址一样，只是在 ts.net 后面加上 :8443。存一个书签。

## 第六步：放进课程的材料，每门课做一次

1. 点 Write，在 Courses 里填课程名字，比如 ECEN4213，点 Add course。
2. 点 Upload lectures，把讲义一起选上。最好用 PDF，这样它连图一起看。PowerPoint 和 Word 也能传，但是只读文字。文件名里要有第几讲的数字，它按数字排顺序。
3. 有 lab 的说明和代码，也可以传，不传也行。
4. 点 Upload old exam，传以前的考卷和答案。一次只放一份考卷，填好是哪次考试、哪个学期，点 Add to the bank。等它拆完，再放下一份。

PowerPoint 的讲义，先打开，用 File 里的 Export 存成 PDF，再上传。

讲义和考卷在你的 Google Drive 里，要先下载到 MacBook，再从网页上传。Google 文档格式的考卷，先下载成 PDF 或 Word。不要用有学生名字的考卷。

## 第七步：出一份题试试

1. 点上面的 Write，在 New exam 里选课程、学期和类型：Quiz、Homework、Midterm Exam 或 Final Exam。先用 Quiz 试，题少，快一些。
2. 选从第几讲到第几讲，填每种题几道、总分、时间和难度。Look at the pictures 这一格打着勾，它就看讲义里的图；不想多花钱，可以去掉。然后点 Write the exam。要等几分钟。
3. 每道题和答案都自己看一遍。黄色的框是它没把握的。可以改，可以删，也可以点 Write another one 换一道，或者从题库里加。
4. 看好以后点 Finish the exam。题目会进题库，记上是这个学期用过的，下次出题自动避开。
5. 点 Exam in Word 或 Exam as PDF 拿考卷，点 Solution in Word 或 Solution as PDF 拿答案。

## 第八步：打分

1. 在这份考卷的页面点 Grade this exam。题目、答案和评分标准会自动带过去，不用再传。
2. 点 Choose folder，选装学生作业的文件夹，再点 Grade the class。
3. 不是在这里出的考卷，就点 Grade，填好学期、课程和名字，自己上传题目和标准答案，再点 Draft the rubric。
4. 要改分，在 Students 表里点那个学生的 Report，改好分数点 Save。标着 Check by hand 的，是它没把握的，要自己看一下。

如果你在 Word 里改了题目或者分数，网页上也要一样改，再重新点一次 Finish the exam 和 Grade this exam，不然打分用的还是旧的。

## 学生作业怎么放

- 全部放在一个文件夹里，每个学生一个 PDF 或一张照片。一个学生有几个文件，就给他建一个子文件夹。
- 从 Canvas 下载的压缩包，解压以后可以直接用。
- 每次作业，同一个学生要用同样的名字或代号，总排名才对得上。
- Word 文件要先存成 PDF。每个学生的文件加起来不要超过 20 MB。

## 自动启动，只设一次

设好以后，每次登录 Ray Mini，三个网页都会自己启动，不用再敲 python app.py。装了实验室管理网页的话，它也会一起启动。哪个网页停了，它会自己重新开。

1. 在 Ray Mini 里打开 GitHub Desktop，在 claude-cookbooks 里点 Fetch origin，再点 Pull origin。
2. 在终端运行下面这一行：

```bash
bash ~/Documents/GitHub/claude-cookbooks/mac_mini/autostart.sh
```

3. 会打开一个新的终端窗口，第一行是 Keep this window open。如果问能不能访问 Documents，点 Allow。
4. 关掉原来那三个运行 python app.py 的窗口。几秒钟以后，新窗口就会接过去。这个新窗口不要关。
5. 切换到管理员账户，在 Tailscale 的设置里，确认登录时自动启动的那一项打开了。

成功的标志：新窗口里三个网页都显示 starting on，MacBook 上三个按钮都能打开。

**Mac mini 重启以后要做的：** 先登录 Ray Mini，等那个终端窗口出来。再按 Control + Command + Q 锁屏，切换到管理员账户，看到 Tailscale 是 Connected，就停在那里。

**程序更新以后：** 点完 Pull origin，关掉那个终端窗口，再运行一次上面那一行。

**不想要了：** 在那一行的最后加一个空格和 off，再运行一次。

## 以后每次用

设好了自动启动，就不用做这一步。

```bash
cd ~/Documents/GitHub/claude-cookbooks/grading_agent
source .venv/bin/activate
python app.py
```

程序更新以后，先在 GitHub Desktop 里点 Fetch origin，再点 Pull origin，再运行一次 pip install -r requirements.txt，然后重新启动。

## 卡住了怎么办

- **No such file or directory：** 分支没有换对，或者没有更新，回到第一步。
- **No module named：** 没有运行 source .venv/bin/activate，或者第二步没装完。
- **Address already in use：** 网页已经在另一个终端窗口里开着。
- **Tailscale 出来一大堆说明：** 命令没有打全，多半是少了最后的 8001。从这里整行复制。
- **网页说 The program did not answer：** 终端里的程序停了，重新启动。
- **网页说 Add your ANTHROPIC_API_KEY：** 第三步没有做成。在 Ray Mini 的终端里按 Control + C 停掉程序，重新运行第三步那一行，开头是 cp，不是 cd。再运行 grep -c ANTHROPIC_API_KEY .env 检查，出来 1 就对了。列表里的 .venv 是 Python 环境，不是 .env。然后重新启动。
- **讲义说 has almost no text：** 这份 PowerPoint 或 Word 里几乎没有文字，换成 PDF 上传。如果是 PDF，就把 Look at the pictures 打上勾。
- **网页说 too much to look at in one step：** 选的讲义加起来页数太多。少选几讲，或者去掉 Look at the pictures 的勾。
- **MacBook 上显示 Safari cannot open the page：** 先打开答疑网页，就是 ts.net 后面什么都不加的那个。答疑也打不开，就是 Tailscale 断了：看 MacBook 上的 Tailscale 是不是 Connected，再去 Mac mini 的管理员账户点 Connect 或 Reconnect。serve 那一行不用重新运行。
- **答疑能开，出题打分打不开：** 去 Ray Mini 看 python app.py 的终端窗口还在不在，再在 Mac mini 上打开 127.0.0.1:8001 试试。
- **Tailscale 老是断：** 它跟着登录的账户走，从管理员账户切换到 Ray Mini，它就会断。所以在 Ray Mini 里启动好网页以后，用 Control + Command + Q 锁屏，切换回管理员账户，看到 Connected，就让 Mac mini 停在那里。不要按 Shift + Command + Q，那是退出登录，网页会停掉。
- **找不到花了多少钱：** 在考卷页面上面，那排按钮的下面有一行小字，Estimated cost so far。

## 要注意的事

- 题目和答案都是草稿。它自己会再做一遍来核对，但是还是会出错，发给学生以前一定要自己看。
- PDF 讲义里的图它能看，但是可能看错，尤其是很小的字和很密的电路图。用到图的题目要多看一眼。
- 看图要多花一点钱，一讲 30 页大约多两毛钱。
- 用真的学生作业以前，先问学校 IT，能不能交给 Claude API 处理。作业页面会发出去，上面写的名字也会一起发出去。
- 先自己批 10 到 20 份，跟它的分数比一比。最后由你决定。
- 出题的估计费用显示在考卷的页面上。准确的数字在 platform.claude.com 的 Usage 或 Cost 页面。
- 讲义、考卷、作业和成绩都存在 Ray Mini 的个人目录下的 grading-data 文件夹，不在 GitHub 的文件夹里。claude-cookbooks 是公开的仓库，考卷和答案不要放进去。
- 网页没有登录这一步，只给自己用，不要公开。
