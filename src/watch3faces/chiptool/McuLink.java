// Based on McuReadProbe from https://github.com/Sichroteph/oneplus-hands-only-aod
// Copyright (c) 2026 Sichroteph, MIT licence. Changes copyright (c) 2026 japie06, MIT licence.
package watch3faces;

import android.os.Binder;
import android.os.IBinder;
import android.os.Parcel;
import java.io.IOException;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;

/** The way to the chip on the watch itself: a hidden system service that adb's shell user may use. */
final class McuLink implements ChipChannel.Link, AutoCloseable {
    private static final int GROUP = 18, MESSAGE = GROUP << 8 | 1;
    private final LinkedBlockingQueue<byte[]> answers = new LinkedBlockingQueue<>();
    private final Object connection;

    McuLink() throws Exception {
        IBinder service = (IBinder) Class.forName("android.os.ServiceManager").getMethod("getService", String.class).invoke(null, "mcu");
        if (service == null) throw new IOException("This watch has no low-power chip service");
        Object manager = Class.forName("android.app.wear.IMcuManager$Stub").getMethod("asInterface", IBinder.class).invoke(null, service);
        IBinder binder = (IBinder) call(manager, "createDataEventConnection", new Class<?>[]{String.class, IBinder.class}, "com.android.shell", new Listener());
        connection = Class.forName("android.app.wear.IDataEventConnection$Stub").getMethod("asInterface", IBinder.class).invoke(null, binder);
        call(connection, "addMessageClassId", new Class<?>[]{int.class, int.class}, GROUP, 0);
        call(connection, "addMessageType", new Class<?>[]{int.class, int.class}, MESSAGE, 2);
    }

    private static Object call(Object target, String name, Class<?>[] types, Object... values) throws Exception {
        Method method = target.getClass().getMethod(name, types);
        method.setAccessible(true);
        return method.invoke(target, values);
    }

    @Override public void send(byte[] packet) throws Exception {
        if (!(Boolean) call(connection, "send", new Class<?>[]{int.class, byte[].class}, MESSAGE, packet)) throw new IOException("The watch refused to pass on a message to the chip");
    }

    @Override public byte[] receive(long waitMillis) throws Exception { return answers.poll(waitMillis, TimeUnit.MILLISECONDS); }

    @Override public void close() throws Exception { call(connection, "destroy", new Class<?>[0]); }

    private static String listenerName() {
        for (String name : new String[]{"android.app.wear.IDataChangeListener", "android.app.wear.IDataChangeListener$Stub"}) {
            try {
                for (Field f : Class.forName(name).getDeclaredFields()) if (f.getType() == String.class && f.getName().contains("DESCRIPTOR")) {
                    f.setAccessible(true);
                    return (String) f.get(null);
                }
            } catch (Exception ignored) { /* try the next one */ }
        }
        return "android.app.wear.IDataChangeListener";
    }

    private final class Listener extends Binder {
        private final String name = listenerName();

        Listener() { attachInterface(null, name); }

        @Override protected boolean onTransact(int code, Parcel in, Parcel out, int flags) {
            if (code == INTERFACE_TRANSACTION) {
                if (out != null) out.writeString(name);
                return true;
            }
            try {
                in.enforceInterface(name);
                in.readInt();
                if (in.dataAvail() > 0 && in.readInt() != 0) {
                    Class<?> type = Class.forName("android.app.wear.McuData");
                    Object value = type.getMethod("readFromParcel", Parcel.class).invoke(null, in);
                    for (Field f : type.getDeclaredFields()) if (f.getType() == byte[].class) {
                        f.setAccessible(true);
                        byte[] bytes = (byte[]) f.get(value);
                        if (bytes != null) answers.offer(bytes);
                    }
                }
                if (out != null) out.writeNoException();
                return true;
            } catch (Throwable problem) {
                problem.printStackTrace();
                return false;
            }
        }
    }
}
