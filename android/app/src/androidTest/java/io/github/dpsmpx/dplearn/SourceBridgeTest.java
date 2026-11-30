package io.github.dpsmpx.dplearn;

import static org.junit.Assert.*;

import android.content.Context;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.UUID;
import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;

@RunWith(AndroidJUnit4.class)
public class SourceBridgeTest {
  private static final String SHA = new String(new char[64]).replace('\0', 'a');
  // Shared v1 test vector from DPKS length-prefixed anchor contract.
  private static final String FINGERPRINT =
      "956f68ffaf648f085cf6839c483d93111b21f0e6293ed77efbecebbfd1b80e19";

  private static JSONObject fixture() throws Exception {
    return new JSONObject()
        .put("schema", SourceBridge.SCHEMA)
        .put("version", 1)
        .put("kind", "book_excerpt")
        .put("source", new JSONObject()
            .put("original_sha256", SHA)
            .put("title", "Учебник")
            .put("section", "Раздел")
            .put("unit", "абзац")
            .put("number", 2)
            .put("anchor", "dpksbook://source/" + SHA + "?id=" + FINGERPRINT))
        .put("text", "Точный текст")
        .put("trust", "unreviewed_source_excerpt")
        .put("provenance", "dpks_original_checked_at_export");
  }

  @Test
  public void importsOnlyExplicitSourceToPrivateInboxWithoutLearningEvents() throws Exception {
    Context context = InstrumentationRegistry.getInstrumentation().getTargetContext();
    File home = new File(context.getCacheDir(), "source-bridge-" + UUID.randomUUID());
    byte[] raw = fixture().toString().getBytes(StandardCharsets.UTF_8);
    try {
      SourceBridge.Entry parsed = SourceBridge.parse(raw);
      assertEquals("Учебник", parsed.title);
      assertEquals("Точный текст", parsed.text);
      try (InputStream in = new ByteArrayInputStream(raw)) {
        SourceBridge.Entry imported = SourceBridge.importSelected(in, home, "personal");
        assertEquals(parsed.name, imported.name);
      }
      List<SourceBridge.Entry> items = SourceBridge.list(home, "personal");
      assertEquals(1, items.size());
      assertEquals(parsed.anchor, items.get(0).anchor);
      assertEquals(0, SourceBridge.list(home, "pilot").size());
      assertFalse(new File(home, "learner/log").exists());
      try {
        SourceBridge.importSelected(new ByteArrayInputStream(raw), home, "personal");
        fail("Existing source was overwritten");
      } catch (IOException expected) {
        assertTrue(expected.getMessage().contains("уже импортирован"));
      }
      SourceBridge.delete(home, "personal", parsed.name);
      assertTrue(SourceBridge.list(home, "personal").isEmpty());
    } finally {
      File inbox = new File(new File(home, "dpks-source-inbox"), "personal");
      File[] files = inbox.listFiles();
      if (files != null) for (File file : files) assertTrue(file.delete());
      if (inbox.isDirectory()) assertTrue(inbox.delete());
      File parent = new File(home, "dpks-source-inbox");
      if (parent.isDirectory()) assertTrue(parent.delete());
      if (home.isDirectory()) assertTrue(home.delete());
    }
  }

  @Test
  public void rejectsStaleOrTamperedAnchorsAndUnknownVersions() throws Exception {
    invalid(() -> SourceBridge.parse(new byte[SourceBridge.MAX_BYTES + 1]));
    final JSONObject alteredAnchor = fixture();
    alteredAnchor.getJSONObject("source").put("anchor",
        "dpksbook://source/" + SHA + "?id="
            + new String(new char[64]).replace('\0', '0'));
    invalid(() -> SourceBridge.parse(bytes(alteredAnchor)));
    final JSONObject wrongVersion = fixture().put("version", 2);
    invalid(() -> SourceBridge.parse(bytes(wrongVersion)));
    final JSONObject unknownField = fixture().put("unexpected", true);
    invalid(() -> SourceBridge.parse(bytes(unknownField)));
    final JSONObject changedText = fixture().put("text", "Текст подменён");
    invalid(() -> SourceBridge.parse(bytes(changedText)));
    invalid(() -> SourceBridge.delete(new File("."), "personal", "../inbox.json"));
    invalid(() -> SourceBridge.list(new File("."), "../../other"));
  }

  private static byte[] bytes(JSONObject data) {
    return data.toString().getBytes(StandardCharsets.UTF_8);
  }

  private interface Checked { void run() throws Exception; }

  private static void invalid(Checked action) {
    try {
      action.run();
      fail("Expected invalid source material to be rejected");
    } catch (Exception expected) {
      assertTrue(expected instanceof IOException);
    }
  }
}
