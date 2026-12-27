English | [中文](instagram.zh.md)

# Set up Instagram

This uses [Business Discovery](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-facebook-login/business-discovery) with Facebook Login.

## What your agent does first

Have your agent add the creators you want to [`web/creators.yaml`](../web/creators.yaml) with `listed: false`. The script tests the token on the first Instagram entry, so start with a creator who has Reels.

## What you do in Meta

1. Switch your Instagram account to a professional account. Search for "professional" in Settings. If your account is private, switching makes it public.
2. Connect a Facebook Page to it. To create one in Instagram, go to **Edit profile > Facebook > Connect > Create a new Facebook Page**. Find the Page ID in the Page's **About** section.
3. Create an app in [Meta for Developers](https://developers.facebook.com/apps/) with the same Facebook login. Choose **Manage messaging & content on Instagram**. I got it working for my own use without App Review. Find the app ID and secret under **App settings > Basic**.
4. In [Graph API Explorer](https://developers.facebook.com/tools/explorer/), select your app and get a user token with `instagram_basic`, `instagram_manage_insights`, `pages_read_engagement`, and `pages_show_list`.

## Enter the token and turn on Instagram

Have your app ID, Page ID, app secret, and user token at hand. Run this from the project folder in your own terminal.

```bash
uv run --python 3.12 --no-project --with pyyaml python web/instagram_token.py
```

Enter the values yourself. The app secret and user token are hidden as you type. Keep them out of your agent's chat.

Once the command succeeds, your agent sets `listed: true` for your Instagram creators and refreshes the list.

Meta's permission can expire after about 90 days. If Meta reports an expiration date, the page warns you on a refresh during the last week. Get a fresh user token and run the same command to renew access.
