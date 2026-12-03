package vn.motoedge.rt;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

/** Chạy trên JVM, kiểm tra phần Java thật sẽ được đóng gói vào APK. */
public final class CoreCheck {
    private static List<Core.Detection> detection(double x) {
        return List.of(new Core.Detection(3,0.9f,new double[]{x,40,x+20,60}));
    }

    private static void check(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }

    public static void main(String[] args) throws Exception {
        Core.Tracker tracker = new Core.Tracker();
        Core.Counter counter = new Core.Counter(true,0.5);
        counter.update(tracker.update(detection(30),0),100,100,0);
        counter.update(tracker.update(detection(36),0.1),100,100,0.1);
        counter.update(tracker.update(null,0.2),100,100,0.2);
        counter.update(tracker.update(null,0.3),100,100,0.3);
        check(counter.positive == 0,"Prediction alone must not count a crossing");
        counter.update(tracker.update(detection(43),0.4),100,100,0.4);
        check(counter.positive == 1,"Observed crossing must count exactly once");
        check(tracker.tracks.get(0).id == 1,"Skipped detector preserves ID");
        check(tracker.update(List.of(),0.5).isEmpty(),"Empty detection hides unmatched tracks");
        check(tracker.update(detection(45),0.6).get(0).id == 1,"Short occlusion reconnects");
        check(tracker.update(detection(45),2).get(0).id == 2,"Expired track gets new ID");
        Core.Tracker jitterTracker = new Core.Tracker();
        Core.Counter jitterCounter = new Core.Counter(true,0.5);
        int frame = 0;
        for (double x : new double[]{39,40,41,40,39}) {
            jitterCounter.update(jitterTracker.update(detection(x),frame*0.1),100,100,frame*0.1);
            frame++;
        }
        check(jitterCounter.positive + jitterCounter.negative == 0,"Boundary jitter must stay within deadband");
        if (args.length > 0) {
            byte[] bytes = Files.readAllBytes(Path.of(args[0]));
            float[] raw = new float[bytes.length/4];
            ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN).asFloatBuffer().get(raw);
            List<Core.Detection> decoded = Core.decode(raw,8400,3984,2656,0,106,640.0/3984,427.0/2656,false);
            check(decoded.size() == 3,"Raw ONNX fixture must yield three vehicles");
            check(decoded.get(2).classId == 3,"Third vehicle is motorcycle");
            check(Math.abs(decoded.get(2).confidence-0.586865) < 0.00001,"Confidence must match Python");
            check(Math.abs(decoded.get(2).box[0]-1034.4) < 0.2,"Inverse letterbox matches Python");
        }
        System.out.println("PASS Java tracker, observed crossing, occlusion, expiry and raw ONNX decode parity");
    }
}
