// Based on McuReadProbe from https://github.com/Sichroteph/oneplus-hands-only-aod
// Copyright (c) 2026 Sichroteph, MIT licence. Changes copyright (c) 2026 japie06, MIT licence.
package watch3faces;

import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** The files of the stand-in face on the chip. Nothing outside its folder can be touched from here. */
final class ChipFiles {
    /** The chip shows the face in this folder whenever a face not made by OnePlus is active. */
    static final String ROOT = "/wf/wf30/";
    private static final Pattern FILE = Pattern.compile("([a-z][a-z0-9_]{0,30}/){0,4}[a-z][a-z0-9_]{0,40}\\.(js|bin)");
    private static final Pattern FOLDER = Pattern.compile("([a-z][a-z0-9_]{0,30}/){0,4}");
    private static final Pattern LINE = Pattern.compile("\\s*\\d+\\s*\\|\\s*(\\d+)\\s*\\|[^|]*\\|\\s*(\\d+)\\s*\\|.*\\|\\s*/\\S*/([^/\\s]+)\\s*");
    private final ChipChannel channel;

    ChipFiles(ChipChannel channel) { this.channel = channel; }

    static String file(String path) throws IOException {
        if (!FILE.matcher(path).matches()) throw new IOException("Not an allowed file: " + path);
        return ROOT + path;
    }

    private static String folder(String path) throws IOException {
        if (!FOLDER.matcher(path).matches()) throw new IOException("Not an allowed folder: " + path);
        return ROOT + path;
    }

    byte[] read(String path) throws Exception { return channel.read(file(path)); }

    /** Writes a file, reads it back and compares. */
    void write(String path, byte[] data) throws Exception {
        channel.write(file(path), data);
        byte[] now = channel.read(file(path));
        if (now == null || !java.util.Arrays.equals(now, data)) throw new IOException("Reading back gave something else: " + path);
    }

    void makeFolder(String path) throws Exception {
        String full = folder(path);
        channel.shell("mkdir " + full.substring(0, full.length() - 1));
    }

    void delete(String path) throws Exception {
        channel.shell("rm " + file(path));
        if (channel.read(file(path)) != null) throw new IOException("Could not delete " + path);
    }

    /** All files below a folder, with their size after a tab. */
    List<String> list(String path) throws Exception {
        List<String> found = new ArrayList<>();
        for (String line : channel.shell("ls " + folder(path)).split("[\\r\\n]+")) {
            Matcher m = LINE.matcher(line);
            if (!m.matches()) continue;
            if (m.group(1).equals("4")) found.addAll(list(path + m.group(3) + "/"));
            else found.add(path + m.group(3) + "\t" + m.group(2));
        }
        return found;
    }
}
