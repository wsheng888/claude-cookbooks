# 实验室管理网页：Mac mini 安装步骤

这个网页管实验室的设备，还有新人进组和学生离组。它跟评审网页在同一个仓库、同一个分支里，也装在 Ray Mini 这个用户里，用同一个 API key。它用 8003。

## 第一步：下载程序

在 Mac mini 上切换到 Ray Mini，打开 GitHub Desktop，在 claude-cookbooks 里点 Fetch origin，再点 Pull origin。

## 第二步：安装，只做一次

新开一个终端窗口，一行一行运行：

```bash
cd ~/Documents/GitHub/claude-cookbooks/lab_agent
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp ~/Documents/GitHub/mobile-robotics-ta/.env .env
```

成功的标志：最后没有 ERROR。

## 第三步：加进自动启动

1. 关掉正在运行那几个网页的终端窗口。
2. 在刚才的窗口里运行：

```bash
bash ~/Documents/GitHub/claude-cookbooks/mac_mini/autostart.sh
```

3. 会打开一个新的终端窗口，这个窗口不要关。里面有一行 Lab: starting on http://127.0.0.1:8003 ，就成功了。
4. 用 Safari 打开 http://127.0.0.1:8003 看一下。

## 第四步：让 MacBook 也能打开，只做一次

1. 按 Control + Command + Q 锁屏，切换到管理员账户。不要退出 Ray Mini。
2. 看到 Tailscale 是 Connected，再在终端运行：

```bash
/Applications/Tailscale.app/Contents/MacOS/Tailscale serve --bg --https=8445 8003
```

它会显示一个网址，跟答疑网页的一样，只是最后多了 :8445。在 MacBook 上打开它。Mac mini 就停在管理员账户。

## 怎么开始用

1. **先加人：** 点 People，把现在的学生一个一个加进去，勾上 Was already in the lab。
2. **再加设备：** 点 Equipment，给一个架子拍张照片传上去，写一句这是哪里，点 Send。它列出认出来的东西，你把不对的勾掉，再点 Save。已经有清单的，直接粘贴进去。
3. **平时：** 写一句话就行，中文英文都可以。比如“Pioneer 借给某某到周五”，“两块声纳板坏了”，“Jetson 在谁那里”。
4. **新人进组：** 在 People 里加上他，会出来一张清单，做完一项勾一项。
5. **学生离组：** 点他的名字，再点 Start the leaving list。他借的东西会自动列出来。全部勾完、东西都还了，才能点 Everything is handed over。
6. **检查 README：** 在他的页面里粘贴 README，点 Check it。它会说新学生接手还缺什么。

## 卡住了怎么办

- **No such file or directory：** 还没有 Pull，回到第一步。
- **自动启动说 The lab page is not installed yet：** 第二步没有做完。
- **网页说 Add your ANTHROPIC_API_KEY：** 第二步最后一行没有做成。
- **MacBook 打不开：** 先试答疑网页。它也打不开，就是 Tailscale 断了，去管理员账户点 Connect。

## 要注意的事

- 密码不要写在这个网页里，也不要写进 GitHub。用密码管理器。
- 网页没有登录这一步，谁能打开，谁就能改。现在只给你自己用，不要公开。
- 数据存在 Ray Mini 个人目录下的 lab-data 文件夹，不在 GitHub 里。有改动的日子会自动留一份备份。
- 手动改表格不花钱。写一句话、传照片、检查 README 会用到 Claude，要花一点 API 的钱。
