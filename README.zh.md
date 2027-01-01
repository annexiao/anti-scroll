# Anti Scroll

你自己的「YouTube」，手机、智能电视、投影仪上都能看，但不会让你一直刷下去。

中文 | [English](README.md)

里面只有你自己选的创作者。

我想知道他们最近讲了什么，又不想错过什么。但每次打开 YouTube 或 Instagram，还没找到我想看的东西，就被别的东西吸引过去了。然后一直往下刷，停不下来。

视频网站的目的就是让你一直刷下去。

我试过靠意志力管住自己，管不住。

![Anti Scroll 截图](docs/screenshot.png)

![电视上的 Anti Scroll](docs/tv.png)

## 能做什么

- **只看自己选的创作者。** 往下刷，刷得到头。
- **谁有更新，谁排在前面。** 红色数字是新视频的数量。点一下「Mark all as seen」，就能清掉所有红色数字。在一台设备上点开过的创作者，其他设备上的红色数字也会消失。
- **任何 YouTube 视频都能加进播放列表。** 在搜索框里输入，再点「Search YouTube」，最多出现 10 个结果，没有推荐。也可以直接粘贴 YouTube 链接。找到后点 + 就加进播放列表。
- **搜创作者和视频标题。** 搜索框在列表最上面。漏打一个字母或一个字也能搜到。打错了或者打反了顺序，搜索不会帮你纠正。
- **搜索和「Most viewed」能找到页面上没显示的视频。** 如果你给一个创作者设了只显示 20 个视频，这两个功能都会从最新的 300 个长视频里找。设成 `show: all`，就从最新的 1,000 个长视频里找。Shorts 和 Instagram Reels 都只看最新的 20 个。
- **把最喜欢的几个视频放在最上面。** 我放了雨声白噪音、拉伸和瑜伽。你可以换成自己的，也可以一个都不放。
- **播放列表。** 新加的视频排在最上面。每播完一个，就从列表里移除一个。播到最后，如果列表里还有视频，就回到最上面接着播。列表空了就停。
- **所有设备共用一个播放列表。** 在手机上加一个视频，大约 15 秒内就能在电视上看到。反过来也一样。断网时改了播放列表，等连上网就会自动同步。
- **点开「Recently played」看播过的视频。** 默认收起来，想再看可以加回播放列表。
- **每天自动刷新几次，你来定。** 只要 `start.sh` 还在运行，每天就会自动刷新 1 到 12 次，默认 1 次。每天有一次会把每个创作者的清单重新读一遍（最多到上面说的数量），其余几次只看最新的视频。刷新越频繁，发给 YouTube 的请求就越多，YouTube 可能会暂时挡掉这些请求。也可以手动刷新，两次之间隔 30 分钟。改了创作者名单可以马上刷。
- **睡前定时。** 点那只睡着的小猫，就能设置多久以后停止播放。
- 手机和电脑都能看。

### 在电视或投影仪上看

有一个电视版 app，支持 Android TV、Google TV，以及运行这两种系统的投影仪。YouTube 创作者和播放列表都跟手机上的一样。一个视频播完，播放列表里的下一个就会自动开始播。

拿一个遥控器就能操作。

- 选中视频封面，长按 OK，加入播放列表。
- 长按左键快退，长按右键快进。按得越久，走得越快。
- 按上键，再按左右键调播放速度，从 0.5 倍到 1.5 倍。
- 按下键看进度，再按一次开关字幕。
- 也能设置睡前定时。

## 开始

### 让你的 AI agent 帮你装

把下面这段话复制给它：

```text
帮我安装和配置 Anti Scroll：
https://github.com/annexiao/anti-scroll

动手之前，先问我五个问题：

1. 我想看哪些创作者？
2. 我想把哪些视频放在页面最上面？也可以不放。
3. 我要不要用 Tailscale，在外面也能用手机看家里电脑上的这个网站？
4. 我要不要看 Instagram Reels？
5. 我要不要在电视或投影仪上看？如果要，我用的是哪一款？

根据我的回答，帮我装好依赖、配置创作者和视频、启动网站，验证能正常打开。
如果我要在电视或投影仪上看，按照 .claude/skills/tv-app/SKILL.md 构建并安装电视版 app。
最后告诉我访问地址，以及以后怎么启动和修改名单。
```

仓库里有一个[给编程 agent 用的电视版 skill](.claude/skills/tv-app/SKILL.md)，教它怎么构建电视版 app、装到电视上，以及怎么改。Claude Code 会自己找到这个 skill。用其他 agent 的话，告诉它去读这个文件就行。

里面还记下了做电视版时的经验。如果你也有一个嵌了 YouTube 视频的网页，想把它变成电视 app，这些笔记可能用得上。

### 自己装

需要 macOS 或 Linux，以及 [uv](https://docs.astral.sh/uv/getting-started/installation/)。

```bash
git clone https://github.com/annexiao/anti-scroll.git && cd anti-scroll && ./start.sh
```

打开 [http://localhost:8736](http://localhost:8736)。

第一次要等几分钟。每读完一个 YouTube 频道，Anti Scroll 会等 20 到 29 秒再读下一个。太快了，YouTube 会把你当成机器人挡掉。

### 换成自己的内容

编辑 [web/creators.yaml](web/creators.yaml)，里面已经有例子了。

- `creators`：你想看的创作者。
- `pinned`：放在页面最上面的 YouTube 视频。不需要的话，删掉整个 `pinned` 列表就行。
- `refreshes_per_day` 设置每天自动刷新几次。可以填 1 到 12，默认是 1。

保存后，点页面上的刷新按钮。

想改网站的样子，改 [web/public/index.html](web/public/index.html)。

## 可选

### 在电视或投影仪上看

电脑上需要装好 Android SDK 和 JDK。电视或投影仪上，在「开发者选项」里打开 USB 调试。

在项目目录里用下面的命令启动网站：

```bash
HOST=0.0.0.0 ./start.sh
```

在项目目录里另开一个终端，把 `<computer-IP>` 和 `<TV-IP>` 分别换成电脑和电视或投影仪的 IP 地址，然后执行：

```bash
tv/scripts/build.sh http://<computer-IP>:8736 && tv/scripts/install.sh <TV-IP>
```

详细步骤见[电视版 skill](.claude/skills/tv-app/SKILL.md)。

### 出门在外也能看

我用 [Tailscale](https://tailscale.com)，在外面用手机访问家里电脑上的网站。

1. 电脑和手机都装好 Tailscale，登录同一个账号。
2. 保持 Anti Scroll 运行，在电脑上另开一个终端，执行：

   ```bash
   tailscale serve --bg --http=8736 8736
   ```

3. 在手机浏览器里打开 `http://<电脑名字>:8736`，把 `<电脑名字>` 换成电脑在 Tailscale 里的名字。

家里的电脑要开着。

### 只在同一个 Wi-Fi 下看

在项目目录里用下面的命令启动网站：

```bash
HOST=0.0.0.0 ./start.sh
```

手机连上同一个 Wi-Fi，打开 `http://<电脑 IP>:8736`。

**这个网站没有密码。** 只在你信任的网络里使用，不要放到公网。

### Instagram

看 Instagram Reels 需要一个 Meta 的 access token。

[Instagram 配置指南](docs/instagram.zh.md)

## 使用限制

- **锁屏后继续听，只能用手机浏览器。** 我在 iPhone 上试过，YouTube 可以。我也试过两次把它做成 iPhone app，两次都是一锁屏就停。Android 和 Instagram 的锁屏播放我还没试过。
- **有些视频得去原网站看。** 有些 Instagram Reels 可以直接在页面上播，有些得去 Instagram。YouTube 也有些视频播不了，点链接就能去原网站。
- **播放列表和睡前定时只支持 YouTube。**
- 不能下载，也不能离线观看。
- **电视版需要 Android TV 或 Google TV，Android 版本至少是 11。** 目前只在一台设备上试过，是 Anker Nebula Mars 3 投影仪。三星和 LG 电视、Roku、Apple TV 都装不了。
- **电视上的视频默认从 480p 开始播。** 那台投影仪播更高清的视频会卡。想换个起始分辨率，改代码里的一个数字就行。
- **电视版只能看 YouTube。** 没有 Instagram，没有置顶视频那一栏，也不能搜索。
- **能打开这个网站的人，看到和改动的都是同一个播放列表。** 如果你是从旧版更新的（以前每个浏览器各存一份），每个浏览器第一次打开新页面时，原来的列表会合并进来。
- YouTube 每个频道只有最新 15 个视频能直接拿到准确的发布日期。更早的视频，如果之前没记下准确日期，显示的就是大概日期。
- **个人自用。** Anti Scroll 用 [yt-dlp](https://github.com/yt-dlp/yt-dlp) 读取 YouTube 的公开页面，不登录账号。[YouTube 服务条款](https://www.youtube.com/t/terms) 不允许未经许可的自动访问。遇到机器人检查或请求过多的提示，Anti Scroll 会暂停刷新三天。

## 许可证

[MIT](LICENSE)

Anti Scroll 是个人项目，与 YouTube 和 Instagram 无关。
