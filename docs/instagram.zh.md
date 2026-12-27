[English](instagram.md) | 中文

# 设置 Instagram

这里用的是 [Business Discovery](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-facebook-login/business-discovery)，通过 Facebook Login 登录。

## 先让 agent 做什么

让 agent 把你想看的创作者加到 [`web/creators.yaml`](../web/creators.yaml)，先设成 `listed: false`。脚本会用第一条 Instagram 记录试一下 token，所以第一条放一个有 Reels 的创作者。

## 你自己在 Meta 做什么

1. 把 Instagram 账号切换成专业账号。在 Settings 里搜 “professional”。如果你的账号原来是私密的，切换后会变成公开账号。
2. 给这个账号连一个 Facebook Page。如果要在 Instagram 里新建，走 **Edit profile > Facebook > Connect > Create a new Facebook Page**。Page ID 在这个 Page 的 **About** 里。
3. 用同一个 Facebook 账号，在 [Meta for Developers](https://developers.facebook.com/apps/) 新建一个 app。选 **Manage messaging & content on Instagram**。我自己用的时候没走 App Review，也跑通了。App ID 和 app secret 在 **App settings > Basic** 里。
4. 打开 [Graph API Explorer](https://developers.facebook.com/tools/explorer/)，选你刚建的 app，拿一个带这几个权限的 user token：`instagram_basic`、`instagram_manage_insights`、`pages_read_engagement` 和 `pages_show_list`。

## 输入 token，开启 Instagram

手边备好 app ID、Page ID、app secret 和 user token。在你自己的终端里进入项目目录，运行这条命令。

```bash
uv run --python 3.12 --no-project --with pyyaml python web/instagram_token.py
```

这几项自己输入。输入 app secret 和 user token 时，终端不会显示它们。别把这两项发到 agent 的聊天里。

命令跑成功后，让 agent 把你选的 Instagram 创作者设成 `listed: true`，然后刷新列表。

Meta 给的权限可能在大约 90 天后到期。如果 Meta 返回了到期日期，到期前一周内刷新列表时，页面会提醒你。重新拿一个 user token，再跑一遍同样的命令就能续上。
