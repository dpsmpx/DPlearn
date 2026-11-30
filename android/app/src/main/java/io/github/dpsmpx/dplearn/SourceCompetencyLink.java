package io.github.dpsmpx.dplearn;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.util.List;
import java.util.Set;

/** A user-selected reference, never learning evidence or a competency status update. */
final class SourceCompetencyLink {
  private static final String MAGIC = "dpks-competency-link.v1\n";
  private static final int MAX_BYTES = 160;

  private SourceCompetencyLink() {}

  private static File target(File home, String space, String filename) throws IOException {
    if (home == null || space == null || !space.matches("[a-z0-9_-]{1,40}")
        || filename == null || !filename.matches("[0-9a-f]{12}-[0-9a-f]{12}\\.json"))
      throw new IOException("Недопустимое имя привязки DPKS");
    return new File(new File(new File(home, "dpks-source-links"), space), filename + ".link");
  }

  static String get(File home, String space, String filename) throws IOException {
    File file = target(home, space, filename);
    if (!file.exists()) return null;
    if (!file.isFile() || file.length() > MAX_BYTES || file.length() <= MAGIC.length()
        || !file.getCanonicalFile().getParentFile().equals(file.getParentFile().getCanonicalFile()))
      throw new IOException("Привязка источника DPKS повреждена");
    byte[] bytes = Files.readAllBytes(file.toPath());
    try {
      String content = StandardCharsets.UTF_8.newDecoder()
          .onMalformedInput(CodingErrorAction.REPORT)
          .onUnmappableCharacter(CodingErrorAction.REPORT)
          .decode(ByteBuffer.wrap(bytes)).toString();
      if (!content.startsWith(MAGIC) || !content.endsWith("\n"))
        throw new IOException("Неизвестная версия привязки DPKS");
      String competency = content.substring(MAGIC.length(), content.length() - 1);
      if (!competency.matches("[a-z0-9][a-z0-9_.-]{0,79}"))
        throw new IOException("Недопустимая компетенция в привязке");
      return competency;
    } catch (CharacterCodingException invalid) {
      throw new IOException("Неверная кодировка привязки", invalid);
    }
  }

  static void bind(File home, String space, String filename, String competency,
                   Set<String> knownCompetencies) throws IOException {
    File dest = target(home, space, filename);
    if (competency == null || !competency.matches("[a-z0-9][a-z0-9_.-]{0,79}")
        || knownCompetencies == null || !knownCompetencies.contains(competency))
      throw new IOException("Выбрана неизвестная компетенция");
    List<SourceBridge.Entry> sources = SourceBridge.list(home, space);
    boolean imported = false;
    for (SourceBridge.Entry entry : sources) {
      if (entry.name.equals(filename)) { imported = true; break; }
    }
    if (!imported) throw new IOException("Источник не импортирован или повреждён");
    File dir = dest.getParentFile();
    if (!dir.isDirectory() && !dir.mkdirs())
      throw new IOException("Невозможно создать хранилище привязок");
    byte[] bytes = (MAGIC + competency + "\n").getBytes(StandardCharsets.UTF_8);
    File staged = File.createTempFile(".dpks-link-", ".tmp", dir);
    try {
      try (FileOutputStream stream = new FileOutputStream(staged)) {
        stream.write(bytes);
        stream.getFD().sync();
      }
      Files.move(staged.toPath(), dest.toPath(), StandardCopyOption.REPLACE_EXISTING);
    } finally {
      if (staged.exists()) staged.delete();
    }
  }

  static void clear(File home, String space, String filename) throws IOException {
    File target = target(home, space, filename);
    if (target.exists() && !target.delete())
      throw new IOException("Не удалось удалить привязку DPKS");
  }
}
