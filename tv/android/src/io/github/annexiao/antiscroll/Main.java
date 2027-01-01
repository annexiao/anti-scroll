package io.github.annexiao.antiscroll;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.util.Log;
import android.view.KeyEvent;
import android.view.WindowManager;
import android.webkit.ConsoleMessage;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.math.BigInteger;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.util.HashMap;
import java.util.Map;

/**
 * One full-screen web page. Every request to HOST is answered here: page files from assets, plus /list/* and /app/*.
 * There is no JavaScript bridge, because YouTube's frame would see it too.
 */
public class Main extends Activity {
  static final String TAG = "ANTISCROLL";
  static final String HOST = "io.github.annexiao.antiscroll"; // the app ID, as in AndroidManifest.xml; YouTube requires an app to identify itself with it
  private WebView web;
  private ListStore list;
  private String pass;
  private volatile boolean ready;
  private final Runnable rest = () -> { if (web != null) web.onPause(); };

  @Override
  protected void onCreate(Bundle b) {
    super.onCreate(b);
    pass = new BigInteger(128, new SecureRandom()).toString(36);
    list = new ListStore(getFilesDir(), server(), this::connectTailscale);
    WebView.setWebContentsDebuggingEnabled(true); // measuring playback needs it; reachable only over adb
    web = new WebView(this);
    web.setBackgroundColor(0xFF000000);
    setContentView(web);
    WebSettings s = web.getSettings();
    s.setJavaScriptEnabled(true);
    s.setDomStorageEnabled(true);
    s.setMediaPlaybackRequiresUserGesture(false);
    s.setAllowFileAccess(false);
    s.setAllowContentAccess(false);
    web.setWebChromeClient(new WebChromeClient() {
      @Override
      public boolean onConsoleMessage(ConsoleMessage m) {
        if (m.message().startsWith(TAG) || m.messageLevel() == ConsoleMessage.MessageLevel.ERROR) Log.i(TAG, m.message());
        return true;
      }
    });
    web.setWebViewClient(new Client());
    web.loadUrl("https://" + HOST + "/index.html");
  }

  /** The address that scripts/build.sh was given. */
  private String server() {
    try (InputStream in = getAssets().open("server.txt")) {
      return new String(ListStore.all(in), StandardCharsets.UTF_8).trim();
    } catch (IOException e) {
      throw new IllegalStateException("built without a server address", e);
    }
  }

  /** Tailscale does not connect by itself after the TV restarts. It takes this message from any app. */
  private void connectTailscale() {
    Log.i(TAG, "asking Tailscale to connect");
    sendBroadcast(new Intent("com.tailscale.ipn.CONNECT_VPN").setClassName("com.tailscale.ipn", "com.tailscale.ipn.IPNReceiver"));
  }

  private class Client extends WebViewClient {
    @Override
    public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) {
      Log.i(TAG, "web engine gone, crashed: " + d.didCrash());
      recreate();
      return true;
    }

    @Override
    public void onPageFinished(WebView v, String url) {
      ready = true;
    }

    @Override
    public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
      if (!r.isForMainFrame() || HOST.equals(r.getUrl().getHost())) return false;
      try {
        startActivity(new Intent(Intent.ACTION_VIEW, r.getUrl()));
      } catch (ActivityNotFoundException e) {
        Log.i(TAG, "nothing opens " + r.getUrl());
      }
      return true;
    }

    /** YouTube says nothing when it refuses the captions; this is where it shows. */
    @Override
    public void onReceivedHttpError(WebView v, WebResourceRequest r, WebResourceResponse e) {
      if (!"/api/timedtext".equals(r.getUrl().getPath())) return;
      Log.i(TAG, "captions refused: " + e.getStatusCode());
      if (r.getUrl().getQueryParameter("tlang") != null) v.evaluateJavascript("window.onCaptionsRefused&&onCaptionsRefused()", null);
    }

    /** Called on a background thread. */
    @Override
    public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
      if (!HOST.equals(r.getUrl().getHost())) return null;
      try {
        return answer(r);
      } catch (IOException e) {
        Log.i(TAG, r.getUrl().getPath() + " failed: " + e);
        return reply(502, "text/plain", new byte[0]);
      }
    }
  }

  private WebResourceResponse answer(WebResourceRequest request) throws IOException {
    Uri u = request.getUrl();
    String path = u.getPath() == null ? "/" : u.getPath();
    if (!path.startsWith("/list/") && !path.startsWith("/app/") && !path.equals("/queue") && !path.equals("/seen")) return asset(path);
    // YouTube's frame can ask for these addresses too, but it cannot read our page, where the pass is.
    if (!hasPass(request)) return reply(404, "text/plain", new byte[0]);
    switch (path) {
      case "/list/saved": {
        byte[] b = list.saved();
        if (b == null) return reply(404, "text/plain", new byte[0]);
        WebResourceResponse r = reply(200, "text/javascript", b);
        r.getResponseHeaders().put("X-Saved-At", String.valueOf(list.savedAt()));
        return r;
      }
      case "/list/fresh": {
        String id = String.valueOf(System.currentTimeMillis());
        WebResourceResponse r = reply(200, "text/javascript", new byte[0]);
        r.setData(list.fresh(id));
        r.getResponseHeaders().put("X-Pending", id);
        return r;
      }
      case "/list/keep":
        list.keep(u.getQueryParameter("id"));
        return reply(200, "text/plain", new byte[0]);
      case "/queue": {
        WebResourceResponse r = reply(200, "application/json", new byte[0]);
        r.setData(list.queue(u.getQueryParameter("changes")));
        return r;
      }
      case "/seen": {
        WebResourceResponse r = reply(200, "application/json", new byte[0]);
        r.setData(list.seen(u.getQueryParameter("sent")));
        return r;
      }
      case "/app/exit":
        runOnUiThread(this::finish);
        return reply(200, "text/plain", new byte[0]);
      case "/app/screen-on":
        runOnUiThread(() -> getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON));
        return reply(200, "text/plain", new byte[0]);
      case "/app/screen-off":
        runOnUiThread(() -> getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON));
        return reply(200, "text/plain", new byte[0]);
      default:
        return reply(404, "text/plain", new byte[0]);
    }
  }

  private WebResourceResponse asset(String path) {
    if (path.equals("/index.html")) return page();
    String type = path.endsWith(".html") ? "text/html" : path.endsWith(".js") ? "text/javascript" : path.endsWith(".css") ? "text/css" : path.endsWith(".svg") ? "image/svg+xml" : null;
    if (type == null || path.contains("..")) return reply(404, "text/plain", new byte[0]);
    try {
      Map<String, String> h = new HashMap<>();
      h.put("Cache-Control", "no-store");
      return new WebResourceResponse(type, "utf-8", 200, "OK", h, getAssets().open(path.substring(1)));
    } catch (IOException e) {
      return reply(404, "text/plain", new byte[0]);
    }
  }

  /** The web engine may spell the header's name in its own way. */
  private boolean hasPass(WebResourceRequest request) {
    for (Map.Entry<String, String> h : request.getRequestHeaders().entrySet()) {
      if (h.getKey().equalsIgnoreCase("X-App") && pass.equals(h.getValue())) return true;
    }
    return false;
  }

  /** Our own page, with this start's pass in it. Without an "allow" header no other site's page can read it. */
  private WebResourceResponse page() {
    try (InputStream in = getAssets().open("index.html")) {
      return reply(200, "text/html", new String(ListStore.all(in), StandardCharsets.UTF_8).replace("{{pass}}", pass).getBytes(StandardCharsets.UTF_8));
    } catch (IOException e) {
      return reply(404, "text/plain", new byte[0]);
    }
  }

  private static WebResourceResponse reply(int code, String type, byte[] body) {
    Map<String, String> h = new HashMap<>();
    h.put("Cache-Control", "no-store");
    return new WebResourceResponse(type, StandardCharsets.UTF_8.name(), code, code == 200 ? "OK" : "Failed", h, new ByteArrayInputStream(body));
  }

  private static String name(int code) {
    switch (code) {
      case KeyEvent.KEYCODE_DPAD_UP: return "up";
      case KeyEvent.KEYCODE_DPAD_DOWN: return "down";
      case KeyEvent.KEYCODE_DPAD_LEFT: return "left";
      case KeyEvent.KEYCODE_DPAD_RIGHT: return "right";
      case KeyEvent.KEYCODE_DPAD_CENTER:
      case KeyEvent.KEYCODE_ENTER:
      case KeyEvent.KEYCODE_NUMPAD_ENTER: return "ok";
      case KeyEvent.KEYCODE_BACK: return "back";
      case KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE:
      case KeyEvent.KEYCODE_MEDIA_PLAY:
      case KeyEvent.KEYCODE_MEDIA_PAUSE: return "playpause";
      default: return null;
    }
  }

  @Override
  public boolean dispatchKeyEvent(KeyEvent e) {
    if (e.getAction() == KeyEvent.ACTION_DOWN && e.getRepeatCount() == 0) Log.i(TAG, "key " + KeyEvent.keyCodeToString(e.getKeyCode()));
    String k = name(e.getKeyCode());
    if (k == null || (k.equals("back") && !ready)) return super.dispatchKeyEvent(e);
    boolean arrow = k.equals("up") || k.equals("down") || k.equals("left") || k.equals("right");
    if (e.getAction() == KeyEvent.ACTION_DOWN && (arrow || k.equals("ok") || e.getRepeatCount() == 0)) {
      if (k.equals("back")) back(); else call("onKey", "'" + k + "'," + e.getRepeatCount());
    }
    if (e.getAction() == KeyEvent.ACTION_UP && (arrow || k.equals("ok"))) call("onKeyUp", "'" + k + "'");
    return true;
  }

  /** Back must work even when the page's script did not start. */
  private void back() {
    web.evaluateJavascript("typeof window.onKey", type -> { if ("\"function\"".equals(type)) call("onKey", "'back'"); else finish(); });
  }

  private void call(String fn, String arg) {
    if (web != null) web.evaluateJavascript("window." + fn + "&&window." + fn + "(" + arg + ")", null);
  }

  @Override
  protected void onStart() {
    super.onStart();
    web.removeCallbacks(rest);
    web.onResume();
    call("onShow", "");
  }

  @Override
  protected void onStop() {
    call("onHide", "");
    getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
    web.postDelayed(rest, 500); // after the page has stopped the player
    super.onStop();
  }

  @Override
  protected void onDestroy() {
    WebView w = web;
    web = null;
    w.removeCallbacks(rest);
    w.destroy();
    super.onDestroy();
  }
}
