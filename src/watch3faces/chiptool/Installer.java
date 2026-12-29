// Based on McuReadProbe from https://github.com/Sichroteph/oneplus-hands-only-aod
// Copyright (c) 2026 Sichroteph, MIT licence. Changes copyright (c) 2026 japie06, MIT licence.
package watch3faces;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

/** Backs up, installs and restores the stand-in face. Every step prints a line that starts with RESULT.
 *
 * The work folder holds:
 *   original.bin      OnePlus's setting.bin, from the backup
 *   files.txt         one line per file: sha256 TAB path on the chip TAB file name in the work folder
 *   replaceable.txt   sha256 of every file that may be overwritten, because it is in a backup or was made by this tool
 */
final class Installer {
    static final String SETTING = "setting.bin";
    static final int TYPE = 0x35;            // this byte says what kind of face it is
    static final byte PICTURES = 2, SCRIPT = 3;  // OnePlus's stand-in, and a face with a script
    private final ChipFiles chip;
    private final Path work;

    Installer(ChipFiles chip, Path work) {
        this.chip = chip;
        this.work = work;
    }

    private static final class Entry {
        String sha, path;
        byte[] data;
        boolean write;
    }

    static String sha(byte[] data) throws Exception {
        StringBuilder text = new StringBuilder();
        for (byte b : MessageDigest.getInstance("SHA-256").digest(data)) text.append(String.format("%02x", b & 255));
        return text.toString();
    }

    static void say(String text) { System.out.println("RESULT " + text); }

    static void checkSetting(byte[] data) throws IOException {
        if (data == null) throw new IOException("There is no " + SETTING + " on the chip");
        if (data.length != 256 || !new String(data, 0, 8, StandardCharsets.US_ASCII).equals("OPPO_WF\0") || (data[TYPE] != PICTURES && data[TYPE] != SCRIPT))
            throw new IOException(SETTING + " looks different from what this tool knows");
    }

    private List<String> lines(String name) throws IOException {
        List<String> result = new ArrayList<>();
        for (String line : Files.readAllLines(work.resolve(name))) if (!line.trim().isEmpty()) result.add(line);
        return result;
    }

    /** OnePlus's own setting.bin from the backup; without a good one nothing is written. */
    private byte[] original() throws Exception {
        byte[] data = Files.readAllBytes(work.resolve("original.bin"));
        checkSetting(data);
        if (data[TYPE] != PICTURES) throw new IOException("original.bin is not OnePlus's original");
        return data;
    }

    private static byte[] withType(byte[] data, byte type) {
        byte[] copy = data.clone();
        copy[TYPE] = type;
        return copy;
    }

    /** Copies every file of the stand-in to the work folder. Changes nothing on the chip. */
    void backup() throws Exception {
        checkSetting(chip.read(SETTING));
        StringBuilder index = new StringBuilder();
        int n = 0;
        for (String found : chip.list("")) {
            String path = found.split("\t")[0];
            byte[] data = chip.read(path);
            if (data == null || data.length != Integer.parseInt(found.split("\t")[1])) throw new IOException("Could not read " + path);
            String name = "backup-" + n++ + ".bin";
            Files.write(work.resolve(name), data);
            index.append(sha(data)).append('\t').append(path).append('\t').append(name).append('\n');
        }
        if (n == 0) throw new IOException("The chip gave no list of files");
        Files.write(work.resolve("backup.txt"), index.toString().getBytes(StandardCharsets.UTF_8));
        say("BACKUP " + n);
        say("DONE backup");
    }

    /** Compares the chip with the files to install. Returns them with write = true where they differ. */
    private List<Entry> compare(byte[] original) throws Exception {
        byte[] now = chip.read(SETTING);
        checkSetting(now);
        if (!sha(withType(now, PICTURES)).equals(sha(original))) throw new IOException(SETTING + " on the chip does not belong to this backup. Make a new backup first");
        say("STANDIN " + (now[TYPE] == PICTURES ? "oneplus" : "script"));
        Set<String> replaceable = new LinkedHashSet<>(lines("replaceable.txt"));
        List<Entry> entries = new ArrayList<>();
        int same = 0, missing = 0, other = 0;
        List<String> unknown = new ArrayList<>();
        for (String line : lines("files.txt")) {
            String[] part = line.split("\t");
            Entry e = new Entry();
            e.sha = part[0];
            e.path = part[1];
            ChipFiles.file(e.path);
            if (e.path.equals(SETTING)) throw new IOException(SETTING + " is made here and cannot be in files.txt");
            e.data = Files.readAllBytes(work.resolve(part[2]));
            if (!sha(e.data).equals(e.sha)) throw new IOException("Damaged on the way to the watch: " + e.path);
            byte[] there = chip.read(e.path);
            if (there == null) missing++;
            else if (sha(there).equals(e.sha)) same++;
            else {
                other++;
                if (!replaceable.contains(sha(there))) unknown.add(e.path);
            }
            e.write = there == null || !sha(there).equals(e.sha);
            entries.add(e);
        }
        say("FILES same=" + same + " missing=" + missing + " different=" + other);
        for (String path : unknown) say("UNKNOWN " + path);
        return unknown.isEmpty() ? entries : null;
    }

    void status() throws Exception {
        compare(original());
        say("DONE status");
    }

    void install() throws Exception {
        byte[] original = original();
        List<Entry> entries = compare(original);
        if (entries == null) throw new IOException("There are files on the chip that are in no backup. Nothing was written");
        Set<String> folders = new LinkedHashSet<>();
        for (Entry e : entries) if (e.write) for (int i = e.path.indexOf('/'); i > 0; i = e.path.indexOf('/', i + 1)) folders.add(e.path.substring(0, i + 1));
        String busy = null;
        // while files are changing, OnePlus's own stand-in must be the active one
        try {
            if (chip.read(SETTING)[TYPE] != PICTURES && anyWrite(entries)) chip.write(SETTING, original);
            for (String folder : folders) chip.makeFolder(folder);
            for (Entry e : entries) if (e.write) {
                busy = e.path;
                chip.write(e.path, e.data);
                busy = null;
                say("WROTE " + e.path);
            }
            byte[] ours = withType(original, SCRIPT);
            if (!sha(chip.read(SETTING)).equals(sha(ours))) chip.write(SETTING, ours);  // last: this switches the face on
            say("DONE install");
        } catch (Exception problem) {
            say("FAILED " + problem.getMessage());
            putBack(original, busy);
        }
    }

    private static boolean anyWrite(List<Entry> entries) {
        for (Entry e : entries) if (e.write) return true;
        return false;
    }

    /** busy: the file that may be half written. Its hash is reported, so that a next try may overwrite it. */
    private void putBack(byte[] original, String busy) {
        for (int i = 0; i < 3; i++) {
            try {
                chip.write(SETTING, original);
            } catch (Exception again) {
                say("ROLLBACK try " + (i + 1) + ": " + again.getMessage());
                continue;
            }
            try {
                byte[] left = busy == null ? null : chip.read(busy);
                if (left != null) say("LEFT " + sha(left) + " " + busy);
            } catch (Exception unreadable) { /* the original is back, that is what counts */ }
            say("ROLLBACK ok");
            return;
        }
        say("ROLLBACK failed");
    }

    /** Makes OnePlus's stand-in active again. With remove, also deletes the files listed in files.txt if they are ours or in a backup. */
    void restore(boolean remove) throws Exception {
        byte[] original = original(), now = chip.read(SETTING);
        checkSetting(now);
        if (!sha(withType(now, PICTURES)).equals(sha(original))) throw new IOException(SETTING + " on the chip does not belong to this backup. Nothing was written");
        if (now[TYPE] != PICTURES) chip.write(SETTING, original);
        say("RESTORED " + SETTING);
        if (remove) {
            Set<String> replaceable = new LinkedHashSet<>(lines("replaceable.txt"));
            for (String line : lines("files.txt")) {
                String[] part = line.split("\t");
                byte[] there = chip.read(part[1]);
                if (there == null || part[1].equals(SETTING)) continue;
                if (sha(there).equals(part[0]) || replaceable.contains(sha(there))) {
                    chip.delete(part[1]);
                    say("DELETED " + part[1]);
                } else say("KEPT " + part[1]);
            }
        }
        say("DONE restore");
    }
}
