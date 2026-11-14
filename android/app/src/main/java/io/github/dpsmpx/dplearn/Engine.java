package io.github.dpsmpx.dplearn;

import android.content.Context;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import java.io.*;
import org.json.*;

final class Engine {
  final Context context;
  final File home, repository;

  Engine(Context context) {
    this.context = context.getApplicationContext();
    home = new File(context.getFilesDir(), "dplearn");
    repository = new File(home, "repository");
  }

  void initialize() throws Exception {
    home.mkdirs();
    long version =
        context.getPackageManager().getPackageInfo(context.getPackageName(), 0).lastUpdateTime;
    File marker = new File(repository, ".version");
    String old =
        marker.exists()
            ? new String(
                java.nio.file.Files.readAllBytes(marker.toPath()),
                java.nio.charset.StandardCharsets.UTF_8)
            : "";
    if (!old.equals(Long.toString(version))) {
      copyAsset("repository", repository);
      java.nio.file.Files.write(
          marker.toPath(),
          Long.toString(version).getBytes(java.nio.charset.StandardCharsets.UTF_8));
    }
    if (!Python.isStarted()) Python.start(new AndroidPlatform(context));
    request("init", new JSONObject());
  }

  private void copyAsset(String name, File dest) throws IOException {
    String[] children = context.getAssets().list(name);
    if (children != null && children.length > 0) {
      dest.mkdirs();
      for (String child : children) copyAsset(name + "/" + child, new File(dest, child));
    } else {
      dest.getParentFile().mkdirs();
      try (InputStream in = context.getAssets().open(name);
          OutputStream out = new FileOutputStream(dest)) {
        byte[] buffer = new byte[8192];
        int n;
        while ((n = in.read(buffer)) != -1) out.write(buffer, 0, n);
      }
    }
  }

  JSONObject request(String operation, JSONObject payload) throws Exception {
    String response =
        Python.getInstance()
            .getModule("mobile")
            .callAttr(
                "call",
                home.getAbsolutePath(),
                repository.getAbsolutePath(),
                operation,
                payload.toString())
            .toString();
    JSONObject result = new JSONObject(response);
    if (!result.optBoolean("ok")) throw new IOException(result.optString("error", "Ошибка ядра"));
    return result.getJSONObject("data");
  }

  static JSONObject object(Object... pairs) {
    JSONObject result = new JSONObject();
    try {
      for (int i = 0; i < pairs.length; i += 2) result.put((String) pairs[i], pairs[i + 1]);
    } catch (JSONException e) {
      throw new IllegalArgumentException(e);
    }
    return result;
  }
}
