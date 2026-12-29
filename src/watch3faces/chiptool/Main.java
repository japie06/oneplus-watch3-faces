// Based on McuReadProbe from https://github.com/Sichroteph/oneplus-hands-only-aod
// Copyright (c) 2026 Sichroteph, MIT licence. Changes copyright (c) 2026 japie06, MIT licence.
package watch3faces;

import java.nio.file.Path;
import java.nio.file.Paths;

/** Runs on the watch: app_process / watch3faces.Main (status|backup|install|restore|restore-remove) (work folder) */
public final class Main {
    public static void main(String[] args) {
        int code = 1;
        try (McuLink link = new McuLink()) {
            code = run(link, args[0], Paths.get(args[1]));
        } catch (Throwable problem) {
            Installer.say("ERROR " + problem);
        }
        System.exit(code);
    }

    static int run(ChipChannel.Link link, String mode, Path work) {
        try {
            ChipChannel channel = new ChipChannel(link);
            channel.connect();
            Installer installer = new Installer(new ChipFiles(channel), work);
            switch (mode) {
                case "status": installer.status(); break;
                case "backup": installer.backup(); break;
                case "install": installer.install(); break;
                case "restore": installer.restore(false); break;
                case "restore-remove": installer.restore(true); break;
                default: throw new IllegalArgumentException("Unknown mode " + mode);
            }
            return 0;
        } catch (Exception problem) {
            Installer.say("ERROR " + problem.getMessage());
            return 1;
        }
    }
}
