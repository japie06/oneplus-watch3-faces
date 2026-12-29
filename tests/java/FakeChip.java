package watch3faces;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayDeque;
import java.util.Arrays;
import java.util.HashMap;
import java.util.Map;

/** Pretends to be the low-power chip, with a folder on this computer as its storage.
 * Faults: refuse=N refuses write number N, damage=N stores it wrongly, silent=N stops answering from there, stuck=N refuses it and all later ones. */
public final class FakeChip implements ChipChannel.Link {
    private final Path storage;
    private final String fault;
    private final int at;
    private int writes;
    private boolean dead;
    private final ArrayDeque<byte[]> out = new ArrayDeque<>();
    private final Map<Integer, ByteArrayOutputStream> streams = new HashMap<>();

    FakeChip(Path storage, String fault) {
        this.storage = storage;
        this.fault = fault.split("=")[0];
        this.at = fault.contains("=") ? Integer.parseInt(fault.split("=")[1]) : 0;
    }

    public static void main(String[] args) {
        System.exit(Main.run(new FakeChip(Paths.get(args[2]), args.length > 3 ? args[3] : ""), args[0], Paths.get(args[1])));
    }

    private Path local(String path) {
        if (!path.startsWith("/wf/wf30/") && !path.equals("/wf/wf30")) throw new AssertionError("outside the stand-in folder: " + path);
        return storage.resolve(path.substring(1));
    }

    private void answer(String command, int a, int b, byte[] data) {
        int code = ByteBuffer.wrap(command.getBytes(StandardCharsets.US_ASCII)).order(ByteOrder.LITTLE_ENDIAN).getInt();
        byte[] all = ByteBuffer.allocate(24 + data.length).order(ByteOrder.LITTLE_ENDIAN).putInt(code).putInt(a).putInt(b).putInt(data.length).putInt(0).putInt(~code).put(data).array();
        for (int i = 0; i < all.length; i += 701) out.add(Arrays.copyOfRange(all, i, Math.min(all.length, i + 701)));  // answers come in pieces
    }

    private static byte[] sync(String tag, byte[] data) {
        return ByteBuffer.allocate(8 + data.length).order(ByteOrder.LITTLE_ENDIAN).put(tag.getBytes(StandardCharsets.US_ASCII)).putInt(data.length).put(data).array();
    }

    @Override public byte[] receive(long wait) { return out.poll(); }

    @Override public void send(byte[] packet) throws Exception {
        if (dead) return;
        ByteBuffer b = ByteBuffer.wrap(packet).order(ByteOrder.LITTLE_ENDIAN);
        String command = new String(packet, 0, 4, StandardCharsets.US_ASCII);
        b.getInt();
        int stream = b.getInt(), remote = b.getInt();
        byte[] data = Arrays.copyOfRange(packet, 24, packet.length);
        if (command.equals("CNXN")) answer("CNXN", 0x01000000, 4096, "device::fake".getBytes(StandardCharsets.UTF_8));
        else if (command.equals("OPEN")) {
            String what = new String(data, StandardCharsets.UTF_8).replace("\0", "");
            answer("OKAY", stream + 1000, stream, new byte[0]);
            if (what.equals("sync:")) streams.put(stream, new ByteArrayOutputStream());
            else {
                answer("WRTE", stream + 1000, stream, shell(what.substring(6)).getBytes(StandardCharsets.UTF_8));
                answer("CLSE", stream + 1000, stream, new byte[0]);
            }
        } else if (command.equals("WRTE")) {
            answer("OKAY", remote, stream, new byte[0]);
            ByteArrayOutputStream all = streams.get(stream);
            all.write(data);
            transfer(stream, remote, all.toByteArray(), new String(data, 0, 4, StandardCharsets.US_ASCII));
        }
    }

    private void transfer(int stream, int remote, byte[] all, String last) throws Exception {
        ByteBuffer b = ByteBuffer.wrap(all).order(ByteOrder.LITTLE_ENDIAN);
        byte[] tag = new byte[4];
        b.get(tag);
        byte[] name = new byte[b.getInt()];
        b.get(name);
        String path = new String(name, StandardCharsets.UTF_8);
        if (last.equals("RECV")) {
            Path file = local(path);
            if (!Files.isRegularFile(file)) {
                answer("WRTE", remote, stream, sync("FAIL", "no such file".getBytes(StandardCharsets.UTF_8)));
                return;
            }
            byte[] data = Files.readAllBytes(file);
            for (int i = 0; i < data.length; i += 3000) answer("WRTE", remote, stream, sync("DATA", Arrays.copyOfRange(data, i, Math.min(data.length, i + 3000))));
            answer("WRTE", remote, stream, sync("DONE", new byte[0]));
        } else if (last.equals("DONE")) {
            writes++;
            boolean hit = writes == at;
            if (hit && fault.equals("silent")) {
                dead = true;
                out.clear();
                return;
            }
            if (hit && fault.equals("refuse") || writes >= at && fault.equals("stuck")) {
                answer("WRTE", remote, stream, sync("FAIL", "refused".getBytes(StandardCharsets.UTF_8)));
                return;
            }
            ByteArrayOutputStream file = new ByteArrayOutputStream();
            while (b.remaining() > 8) {
                b.get(tag);
                byte[] part = new byte[b.getInt()];
                if (!new String(tag, StandardCharsets.US_ASCII).equals("DATA")) break;
                b.get(part);
                file.write(part);
            }
            byte[] data = file.toByteArray();
            if (hit && fault.equals("damage")) data[data.length / 2] ^= 1;
            Path target = local(path.substring(0, path.lastIndexOf(',')));
            Files.write(target, data);  // fails when the folder was not made first, like the chip
            answer("WRTE", remote, stream, sync("OKAY", new byte[0]));
        }
    }

    private String shell(String line) throws Exception {
        String[] word = line.split(" ");
        Path target = local(word[1].endsWith("/") ? word[1].substring(0, word[1].length() - 1) : word[1]);
        StringBuilder text = new StringBuilder("#>" + line + "\r\n");
        if (word[0].equals("mkdir")) target.toFile().mkdir();
        else if (word[0].equals("rm")) Files.deleteIfExists(target);
        else if (word[0].equals("ls")) {
            text.append(" Id | Type | Mode |  Size  | Atime    | Mtime    | Path\r\n");
            int n = 0;
            File[] files = target.toFile().listFiles();
            for (File f : files == null ? new File[0] : files)
                text.append(String.format(" %-2d | %d    | 8000 | %-6d | 0       h| 0       h| %s/%s\r\n", n++, f.isDirectory() ? 4 : 8, f.isDirectory() ? 0 : f.length(), word[1], f.getName()));
        } else throw new AssertionError("command that is not allowed: " + line);
        return text + "#>\r\n#>exit\r\no_shell exit\r\n#>";
    }
}
