package io.github.annexiao.antiscroll;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;

/** The video list: every download gets its own pending file, and is kept only after the page has read it successfully. */
class ListStore {
  private static final int CONNECT_MS = 5_000, LIMIT_MS = 10_000;
  private static final int RETRY_MS = 2_000, RETRY_UNTIL_MS = 15_000; // Tailscale took about 6 s to connect
  private static final int MAX_BYTES = 20_000_000;
  private static final Object LOCK = new Object(); // an earlier activity may still be downloading
  private final String site;
  private final File dir, saved;
  private final Runnable connect;

  /** site: http://address:port of the computer that runs start.sh. connect: asks Tailscale to connect, when the site is reached through it. */
  ListStore(File dir, String site, Runnable connect) {
    this.dir = dir;
    this.site = site.replaceAll("/+$", "") + "/";
    this.connect = throughTailscale(site) ? connect : () -> {};
    saved = new File(dir, "videos.js");
  }

  /** Tailscale's names end in .ts.net; its addresses are 100.64.0.0 to 100.127.255.255. */
  static boolean throughTailscale(String site) {
    return site.matches("https?://([^/:]+\\.ts\\.net|100\\.(6[4-9]|[7-9]\\d|1[01]\\d|12[0-7])\\.\\d+\\.\\d+)([:/].*)?");
  }

  /** The last good list, or null. */
  byte[] saved() throws IOException {
    synchronized (LOCK) {
      return saved.exists() ? Files.readAllBytes(saved.toPath()) : null;
    }
  }

  private File pending(String id) {
    return new File(dir, "pending-" + id + ".js");
  }

  long savedAt() {
    return saved.lastModified();
  }

  /**
   * A stream that gets its content when it is first read. The web engine asks for all addresses on one thread but reads
   * each answer on its own, so a slow server holds up nothing.
   */
  private abstract static class Later extends InputStream {
    private InputStream body;

    abstract byte[] get() throws IOException;

    private InputStream body() throws IOException {
      if (body == null) body = new ByteArrayInputStream(get());
      return body;
    }

    @Override
    public int read() throws IOException {
      return body().read();
    }

    @Override
    public int read(byte[] b, int off, int len) throws IOException {
      return body().read(b, off, len);
    }
  }

  /** The new list; fails when it cannot be fetched whole. */
  InputStream fresh(String id) {
    return new Later() {
      @Override
      byte[] get() throws IOException {
        return downloadPatiently(id);
      }
    };
  }

  /** The playlist after `changes` (a JSON list, or null to only ask), as {"status": 200, "body": {...}}; status 0 = no answer. */
  InputStream queue(String changes) {
    return answer("queue", changes == null ? null : "{\"changes\":" + changes + "}");
  }

  /** What was seen on any device, after `sent` (JSON: rev and changes); answered like the playlist. */
  InputStream seen(String sent) {
    return answer("seen", sent);
  }

  private InputStream answer(String what, String sent) {
    return new Later() {
      @Override
      byte[] get() {
        String text;
        try {
          text = askSite(what, sent);
        } catch (IOException e) {
          text = "{\"status\":0}";
        }
        return text.getBytes(StandardCharsets.UTF_8);
      }
    };
  }

  private String askSite(String what, String sent) throws IOException {
    HttpURLConnection c = (HttpURLConnection) new URL(site + what).openConnection();
    c.setConnectTimeout(CONNECT_MS);
    c.setReadTimeout(LIMIT_MS);
    c.setUseCaches(false);
    try {
      if (sent != null) {
        c.setDoOutput(true);
        c.setRequestProperty("X-Channels", "1");
        c.setRequestProperty("Content-Type", "application/json");
        c.getOutputStream().write(sent.getBytes(StandardCharsets.UTF_8));
      }
      int status = c.getResponseCode();
      if (status != 200) return "{\"status\":" + status + "}";
      try (InputStream in = c.getInputStream()) {
        return "{\"status\":200,\"body\":" + new String(all(in), StandardCharsets.UTF_8) + "}";
      }
    } finally {
      c.disconnect();
    }
  }

  static byte[] all(InputStream in) throws IOException {
    ByteArrayOutputStream out = new ByteArrayOutputStream();
    byte[] b = new byte[65536];
    for (int n; (n = in.read(b)) > 0; ) {
      out.write(b, 0, n);
      if (out.size() > MAX_BYTES) throw new IOException("too large");
    }
    return out.toByteArray();
  }

  private byte[] downloadPatiently(String id) throws IOException {
    long asked = 0; // when Tailscale was asked: the time to try again counts from then
    while (true) {
      try {
        return download(id);
      } catch (IOException e) {
        if (asked == 0) {
          asked = System.nanoTime();
          connect.run();
        } else if ((System.nanoTime() - asked) / 1_000_000 > RETRY_UNTIL_MS - RETRY_MS) throw e;
        try {
          Thread.sleep(RETRY_MS);
        } catch (InterruptedException stop) {
          throw e;
        }
      }
    }
  }

  private byte[] download(String id) throws IOException {
    HttpURLConnection c = (HttpURLConnection) new URL(site + "videos.js").openConnection();
    c.setConnectTimeout(CONNECT_MS);
    c.setReadTimeout(LIMIT_MS);
    c.setUseCaches(false);
    try {
      if (c.getResponseCode() != 200) throw new IOException("HTTP " + c.getResponseCode());
      byte[] body;
      try (InputStream in = c.getInputStream()) {
        body = all(in);
      }
      Files.write(pending(id).toPath(), body);
      return body;
    } finally {
      c.disconnect();
    }
  }

  /** The page could read this download: it becomes the saved list. Older downloads are thrown away. */
  void keep(String id) throws IOException {
    if (id == null || !id.matches("\\d+")) throw new IOException("no such download");
    synchronized (LOCK) {
      Files.move(pending(id).toPath(), saved.toPath(), StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
      File[] rest = dir.listFiles((d, name) -> name.startsWith("pending-"));
      long old = System.currentTimeMillis() - 600_000;
      if (rest != null) for (File f : rest) if (f.lastModified() < old) f.delete();
    }
  }
}
