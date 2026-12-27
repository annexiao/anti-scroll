"""Get a long-lived Instagram token and store it for fetch_instagram.py. Run it yourself, in your own terminal:

    uv run --python 3.12 --no-project --with pyyaml python web/instagram_token.py

What you need first is in docs/instagram.md. It asks for four things; the two secret ones are not shown while
you paste them: the app id and app secret of your Meta app, the id of the Facebook Page your Instagram account is
connected to, and a user token from Graph API Explorer. It then
  1. trades the short token (about one hour) for a long one,
  2. finds the Instagram account behind the Page, and prefers the Page's own token when that one works,
  3. asks Meta when the chosen token ends,
  4. tries one real query for the first Instagram creator in creators.yaml, and only if that works
  5. writes ~/.config/anti-scroll/instagram.env (readable by you only).
The app secret is used for steps 1 and 3 and is not stored. Run this again when the page says the token is ending.
"""

import getpass
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

from creators import load
from fetch_instagram import API, ENV


def get(path: str, **params) -> dict:
    """One GET. An error is raised with Meta's numbers only: the URL carries secrets and is never shown."""
    try:
        with urllib.request.urlopen(f"{API}/{path}?" + urllib.parse.urlencode(params), timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            code = json.load(e)["error"].get("code")
        except (ValueError, KeyError, AttributeError, TypeError):
            code = None
        raise RuntimeError(f"HTTP {e.code}, Meta error code {code if isinstance(code, int) else 'unknown'}") from None
    except (OSError, ValueError) as e:
        raise RuntimeError(f"no usable answer: {type(e).__name__}") from None


def works(user_id: str, token: str, username: str) -> bool:
    fields = f"business_discovery.username({username}){{media.limit(1){{permalink}}}}"
    try:
        return bool(get(user_id, fields=fields, access_token=token)["business_discovery"]["media"]["data"])
    except (RuntimeError, KeyError):
        return False


def stop(why: str) -> int:
    print(f"{why}\nNothing was changed.")
    return 1


def main() -> int:
    names = [c["id"] for c in load() if c["source"] == "instagram"]
    if not names:
        return stop("creators.yaml has no Instagram creator to try the token with.")
    app_id = input("App id: ").strip()
    page_id = input("Facebook Page id: ").strip()
    secret = getpass.getpass("App secret (hidden): ").strip()
    short = getpass.getpass("User token from Graph API Explorer (hidden): ").strip()
    if not (app_id.isdigit() and page_id.isdigit() and secret and short):
        return stop("One of the four is missing, or an id is not a number.")
    try:
        token = get("oauth/access_token", grant_type="fb_exchange_token", client_id=app_id,
                    client_secret=secret, fb_exchange_token=short)["access_token"]
        page = get(page_id, fields="access_token,instagram_business_account", access_token=token)
        user_id = page["instagram_business_account"]["id"]
    except RuntimeError as e:
        return stop(f"Meta refused: {e}")
    except KeyError as e:
        return stop(f"Meta's answer has no {e}. Is the Instagram account a professional one, and connected to this Page?")
    if page.get("access_token") and works(user_id, page["access_token"], names[0]):
        token = page["access_token"]
    elif not works(user_id, token, names[0]):
        return stop(f"The token was traded, but a test query for {names[0]} returned nothing.")
    ends = 0  # 0 = not known, or no end. Of Meta's two dates the earlier one counts.
    try:
        d = get("debug_token", input_token=token, access_token=f"{app_id}|{secret}")["data"]
        ends = min((t for t in (d.get("expires_at"), d.get("data_access_expires_at")) if t), default=0)
    except (RuntimeError, KeyError):
        print("Meta did not say when the token ends; the page will tell you when it stops working.")
    ENV.parent.mkdir(parents=True, exist_ok=True)
    new = ENV.with_suffix(".new")
    new.unlink(missing_ok=True)  # created anew, so it is private from its first byte; the old token stays until the end
    with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        f.write(f"IG_TOKEN='{token}'\nIG_USER_ID={user_id}\nIG_TOKEN_EXPIRES={ends}\n")
    new.replace(ENV)
    print(f"Stored in {ENV}. Now set `listed: true` for your Instagram creators and refresh the page's list.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
