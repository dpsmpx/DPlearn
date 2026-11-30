package io.github.dpsmpx.dplearn;

import java.io.*;
import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.*;
import org.json.*;

/**
 * Explicit, offline inbox for DPKS source references. These files are NOT learning attempts,
 * graded evidence, facts, mastery updates, or inputs to the independent DPLearn core.
 */
final class SourceBridge {
  static final String SCHEMA = "dpks-dplearn.source.v1";
  static final int MAX_BYTES = 96_000;
  private static final int MAX_ITEMS = 128;
  private static final String URI_PREFIX = "dpksbook://source/";

  static final class Entry {
    final String name, title, section, text, anchor, originalSha;

    Entry(String name, String title, String section, String text, String anchor,
          String originalSha) {
      this.name = name;
      this.title = title;
      this.section = section;
      this.text = text;
      this.anchor = anchor;
      this.originalSha = originalSha;
    }
  }

  private SourceBridge() {}

  static Entry parse(byte[] raw) throws IOException {
    if (raw == null || raw.length == 0 || raw.length > MAX_BYTES)
      throw new IOException("Материал DPKS слишком велик или пуст");
    try {
      String json = StandardCharsets.UTF_8.newDecoder()
          .onMalformedInput(CodingErrorAction.REPORT)
          .onUnmappableCharacter(CodingErrorAction.REPORT)
          .decode(ByteBuffer.wrap(raw)).toString();
      JSONObject root = new JSONObject(json);
      if (root.length() != 7 || !SCHEMA.equals(string(root, "schema"))
          || !"book_excerpt".equals(string(root, "kind"))
          || !"unreviewed_source_excerpt".equals(string(root, "trust"))
          || !"dpks_original_checked_at_export".equals(string(root, "provenance"))
          || !(root.get("version") instanceof Integer) || root.getInt("version") != 1)
        throw new IOException("Неподдерживаемая версия или статус материала DPKS");
      JSONObject source = root.getJSONObject("source");
      if (source.length() != 6) throw new IOException("Неизвестные поля источника");
      String sha = string(source, "original_sha256");
      String title = string(source, "title");
      String section = string(source, "section");
      String unit = string(source, "unit");
      String anchor = string(source, "anchor");
      String text = string(root, "text");
      Object numberValue = source.get("number");
      if (!(numberValue instanceof Integer)) throw new IOException("Неверный номер фрагмента");
      int number = source.getInt("number");
      if (!sha.matches("[0-9a-f]{64}") || title.trim().isEmpty() || title.length() > 250
          || section.trim().isEmpty() || section.length() > 500 || text.isEmpty()
          || text.length() > 20_000 || number <= 0
          || !(unit.equals("абзац") || unit.equals("фрагмент")))
        throw new IOException("Некорректные границы или идентификатор источника");
      String fingerprint = fingerprint(section, unit, number, text);
      if (!anchor.equals(URI_PREFIX + sha + "?id=" + fingerprint))
        throw new IOException("Несоответствие цитаты и source anchor");
      return new Entry(sha.substring(0, 12) + "-" + fingerprint.substring(0, 12) + ".json",
          title, section, text, anchor, sha);
    } catch (CharacterCodingException | JSONException invalid) {
      throw new IOException("Некорректный JSON/UTF-8 материала DPKS", invalid);
    }
  }

  private static String string(JSONObject json, String key) throws JSONException, IOException {
    Object value = json.get(key);
    if (!(value instanceof String)) throw new IOException("Ожидалось текстовое поле: " + key);
    return (String) value;
  }

  private static String fingerprint(String section, String unit, int number, String text)
      throws IOException {
    String payload = section.length() + ":" + section + unit.length() + ":" + unit
        + number + ":" + text.length() + ":" + text;
    try {
      byte[] digest = MessageDigest.getInstance("SHA-256")
          .digest(payload.getBytes(StandardCharsets.UTF_8));
      StringBuilder hex = new StringBuilder(64);
      for (byte b : digest) {
        hex.append(Character.forDigit((b >>> 4) & 15, 16));
        hex.append(Character.forDigit(b & 15, 16));
      }
      return hex.toString();
    } catch (NoSuchAlgorithmException absent) {
      throw new IOException("SHA-256 недоступен", absent);
    }
  }

  private static File folder(File home, String space) throws IOException {
    if (home == null || space == null || !space.matches("[a-z0-9_-]{1,40}"))
      throw new IOException("Недопустимое пространство обучения");
    return new File(new File(home, "dpks-source-inbox"), space);
  }

  private static byte[] bounded(InputStream input) throws IOException {
    if (input == null) throw new IOException("Файл источника недоступен");
    ByteArrayOutputStream output = new ByteArrayOutputStream();
    byte[] buffer = new byte[8192];
    int read;
    while ((read = input.read(buffer)) != -1) {
      if (Thread.currentThread().isInterrupted() || read > MAX_BYTES - output.size())
        throw new IOException("Импорт отменён или превышает 96 000 байт");
      output.write(buffer, 0, read);
    }
    return output.toByteArray();
  }

  static Entry importSelected(InputStream input, File home, String space) throws IOException {
    byte[] raw = bounded(input);
    byte[] canonical = null;
    try {
      Entry entry = parse(raw);
      // Persist only normalized fields, never duplicate JSON keys or trailing parser junk.
      try {
        canonical = new JSONObject(new String(raw, StandardCharsets.UTF_8))
            .toString().getBytes(StandardCharsets.UTF_8);
      } catch (JSONException invalid) {
        throw new IOException("Некорректный импорт источника", invalid);
      }
      if (canonical.length > MAX_BYTES) throw new IOException("Материал слишком велик");
      parse(canonical);
      File root = folder(home, space);
      if (!root.isDirectory() && !root.mkdirs()) throw new IOException("Не удалось создать inbox");
      File[] existing = root.listFiles();
      if (existing == null || existing.length >= MAX_ITEMS)
        throw new IOException("Лимит импортированных источников DPKS достигнут");
      File dest = new File(root, entry.name);
      if (dest.exists()) throw new IOException("Фрагмент уже импортирован; замена запрещена");
      File staged = File.createTempFile(".dpks-", ".tmp", root);
      try {
        try (FileOutputStream output = new FileOutputStream(staged)) {
          output.write(canonical);
          output.getFD().sync();
        }
        // Default Files.move refuses an existing destination: imported material is never replaced.
        Files.move(staged.toPath(), dest.toPath());
      } finally {
        if (staged.exists()) staged.delete();
      }
      return entry;
    } finally {
      Arrays.fill(raw, (byte) 0);
      if (canonical != null) Arrays.fill(canonical, (byte) 0);
    }
  }

  static List<Entry> list(File home, String space) throws IOException {
    File root = folder(home, space);
    if (!root.exists()) return Collections.emptyList();
    if (!root.isDirectory()) throw new IOException("Inbox повреждён");
    File[] files = root.listFiles();
    if (files == null || files.length > MAX_ITEMS) throw new IOException("Inbox недоступен или полон");
    Arrays.sort(files, Comparator.comparing(File::getName));
    List<Entry> items = new ArrayList<>();
    for (File file : files) {
      if (!file.getName().matches("[0-9a-f]{12}-[0-9a-f]{12}\\.json")
          || !file.isFile() || !file.getCanonicalFile().getParentFile().equals(root.getCanonicalFile())
          || file.length() > MAX_BYTES) throw new IOException("Недопустимый файл inbox");
      byte[] raw = Files.readAllBytes(file.toPath());
      try {
        Entry entry = parse(raw);
        if (!entry.name.equals(file.getName())) throw new IOException("Неверный файл источника");
        items.add(entry);
      } finally {
        Arrays.fill(raw, (byte) 0);
      }
    }
    return items;
  }

  static void delete(File home, String space, String filename) throws IOException {
    if (filename == null || !filename.matches("[0-9a-f]{12}-[0-9a-f]{12}\\.json"))
      throw new IOException("Недопустимое имя материала");
    File root = folder(home, space).getCanonicalFile();
    File file = new File(root, filename).getCanonicalFile();
    if (!file.getParentFile().equals(root) || !file.isFile())
      throw new IOException("Недопустимый файл источника");
    // Never leave a stale association that a later re-import could inherit.
    SourceCompetencyLink.clear(home, space, filename);
    if (!file.delete())
      throw new IOException("Не удалось удалить материал");
  }
}
