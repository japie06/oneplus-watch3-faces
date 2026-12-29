// Based on McuReadProbe from https://github.com/Sichroteph/oneplus-hands-only-aod
// Copyright (c) 2026 Sichroteph, MIT licence. Changes copyright (c) 2026 japie06, MIT licence.
package watch3faces;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;

/** Talks to the low-power chip. The chip understands adb's own protocol, packed in messages. */
final class ChipChannel {
    /** Carries packets to and from the chip. On the watch this is McuLink, in the tests a pretend chip. */
    interface Link {
        void send(byte[] packet) throws Exception;

        /** The next piece of the answer, or null when nothing came in time. */
        byte[] receive(long waitMillis) throws Exception;
    }

    private static final int BLOCK = 1024, LARGEST = 1 << 20;
    private final Link link;
    private byte[] buffer = new byte[0];
    private int nextStream = 20;

    ChipChannel(Link link) { this.link = link; }

    private static final class Packet {
        String command;
        int remote, local;
        byte[] data;
    }

    private void send(String command, int a, int b, byte[] data) throws Exception {
        int code = ByteBuffer.wrap(command.getBytes(StandardCharsets.US_ASCII)).order(ByteOrder.LITTLE_ENDIAN).getInt(), sum = 0;
        for (byte x : data) sum += x & 255;
        link.send(ByteBuffer.allocate(24 + data.length).order(ByteOrder.LITTLE_ENDIAN)
                .putInt(code).putInt(a).putInt(b).putInt(data.length).putInt(sum).putInt(~code).put(data).array());
    }

    private byte[] take(int count, long deadline) throws Exception {
        while (buffer.length < count) {
            long wait = deadline - System.currentTimeMillis();
            byte[] part = wait > 0 ? link.receive(wait) : null;
            if (part == null) throw new IOException("The chip did not answer in time");
            int old = buffer.length;
            buffer = Arrays.copyOf(buffer, old + part.length);
            System.arraycopy(part, 0, buffer, old, part.length);
        }
        byte[] result = Arrays.copyOf(buffer, count);
        buffer = Arrays.copyOfRange(buffer, count, buffer.length);
        return result;
    }

    private Packet read(long deadline) throws Exception {
        byte[] head = take(24, deadline);
        ByteBuffer b = ByteBuffer.wrap(head).order(ByteOrder.LITTLE_ENDIAN);
        int code = b.getInt(), remote = b.getInt(), local = b.getInt(), length = b.getInt(), sum = b.getInt(), magic = b.getInt();
        if (magic != ~code || length < 0 || length > 65536) throw new IOException("The chip sent an unreadable answer");
        Packet p = new Packet();
        p.command = new String(head, 0, 4, StandardCharsets.US_ASCII);
        p.remote = remote;
        p.local = local;
        p.data = take(length, deadline);
        return p;
    }

    private Packet read(int stream, long deadline) throws Exception {
        while (true) {
            Packet p = read(deadline);
            if (p.local == stream) return p;
        }
    }

    /** Says hello and returns how the chip names itself. */
    String connect() throws Exception {
        send("CNXN", 0x01000000, 4096, "host::\0".getBytes(StandardCharsets.UTF_8));
        Packet p = read(System.currentTimeMillis() + 12000);
        if (!p.command.equals("CNXN")) throw new IOException("The chip refused the connection");
        return new String(p.data, StandardCharsets.UTF_8);
    }

    /** Runs one command on the chip. Only ChipFiles calls this, with commands it checked. */
    String shell(String command) throws Exception {
        int stream = nextStream++;
        long deadline = System.currentTimeMillis() + 20000;
        ByteArrayOutputStream text = new ByteArrayOutputStream();
        send("OPEN", stream, 0, ("shell:" + command + "\0").getBytes(StandardCharsets.UTF_8));
        while (true) {
            Packet p = read(stream, deadline);
            if (p.command.equals("WRTE")) {
                text.write(p.data);
                send("OKAY", stream, p.remote, new byte[0]);
            } else if (p.command.equals("CLSE")) {
                send("CLSE", stream, p.remote, new byte[0]);
                return text.toString("UTF-8");
            }
        }
    }

    /** One file transfer. */
    private final class Transfer {
        final int stream = nextStream++, remote;
        final long deadline;
        final ByteArrayOutputStream answer = new ByteArrayOutputStream();

        Transfer(long millis) throws Exception {
            deadline = System.currentTimeMillis() + millis;
            send("OPEN", stream, 0, "sync:\0".getBytes(StandardCharsets.UTF_8));
            Packet p = read(stream, deadline);
            if (!p.command.equals("OKAY")) throw new IOException("The chip refused a file transfer");
            remote = p.remote;
        }

        /** Handles one packet; returns true when it confirmed something we sent. */
        boolean step() throws Exception {
            Packet p = read(stream, deadline);
            if (p.command.equals("CLSE")) throw new IOException("The chip stopped the file transfer");
            if (p.command.equals("WRTE")) {
                answer.write(p.data);
                send("OKAY", stream, remote, new byte[0]);
            }
            return p.command.equals("OKAY");
        }

        void message(String tag, int value, byte[] data) throws Exception {
            send("WRTE", stream, remote, ByteBuffer.allocate(8 + data.length).order(ByteOrder.LITTLE_ENDIAN)
                    .put(tag.getBytes(StandardCharsets.US_ASCII)).putInt(value).put(data).array());
            while (!step()) { /* keep reading */ }
        }

        byte[] answerBytes(int from, int count) throws Exception {
            while (answer.size() < from + count) step();
            return Arrays.copyOfRange(answer.toByteArray(), from, from + count);
        }

        void close() throws Exception { send("CLSE", stream, remote, new byte[0]); }
    }

    /** The contents of a file, or null when the chip has no such file. */
    byte[] read(String path) throws Exception {
        Transfer t = new Transfer(90000);
        byte[] name = path.getBytes(StandardCharsets.UTF_8);
        t.message("RECV", name.length, name);
        ByteArrayOutputStream file = new ByteArrayOutputStream();
        for (int at = 0; ; ) {
            ByteBuffer head = ByteBuffer.wrap(t.answerBytes(at, 8)).order(ByteOrder.LITTLE_ENDIAN);
            byte[] tag = new byte[4];
            head.get(tag);
            int length = head.getInt();
            String kind = new String(tag, StandardCharsets.US_ASCII);
            if (kind.equals("DONE")) {
                t.close();
                return file.toByteArray();
            }
            if (length < 0 || length > LARGEST) throw new IOException("The chip sent an unreadable file");
            byte[] data = t.answerBytes(at + 8, length);
            if (kind.equals("FAIL")) {
                t.close();
                return null;
            }
            if (!kind.equals("DATA")) throw new IOException("The chip sent an unreadable file");
            file.write(data);
            at += 8 + length;
        }
    }

    void write(String path, byte[] data) throws Exception {
        Transfer t = new Transfer(240000);
        byte[] name = (path + ",33188").getBytes(StandardCharsets.UTF_8);  // 33188 = an ordinary file
        t.message("SEND", name.length, name);
        for (int at = 0; at < data.length; at += BLOCK) {
            byte[] part = Arrays.copyOfRange(data, at, Math.min(data.length, at + BLOCK));
            t.message("DATA", part.length, part);
        }
        t.message("DONE", (int) (System.currentTimeMillis() / 1000), new byte[0]);
        String result = new String(t.answerBytes(0, 4), StandardCharsets.US_ASCII);
        if (!result.equals("OKAY")) throw new IOException("The chip refused to write " + path);
        t.close();
    }
}
