package vn.motoedge.rt;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.media.MediaMetadataRetriever;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.View;
import android.view.WindowManager;
import android.view.WindowInsetsController;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.SeekBar;
import android.widget.Spinner;
import android.widget.TextView;
import java.io.File;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.PrintWriter;
import java.security.MessageDigest;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;
import org.json.JSONObject;

public final class MainActivity extends Activity {
    private static final int PICK_VIDEO = 100, SAVE_LOGS = 101;
    private static final double FPS = 15;
    private static final long PERIOD_NS = Math.round(1e9 / FPS);
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private volatile boolean stopRequested;
    private boolean running;
    private boolean pendingAutoPlay;
    private Uri videoUri;
    private File completedRun;
    private TextView status, counts, lineLabel;
    private Spinner mode, classes, axis;
    private SeekBar linePosition;
    private Button runButton, pickButton, sampleButton, stopButton, exportButton;
    private Preview preview;

    private final class Preview extends ImageView {
        CountDownLatch drawn;
        volatile long drawnAt;

        Preview() {
            super(MainActivity.this);
            setScaleType(ScaleType.FIT_CENTER);
            setBackgroundColor(Color.rgb(18, 25, 35));
        }

        @Override protected void onDraw(Canvas canvas) {
            super.onDraw(canvas);
            drawnAt = SystemClock.elapsedRealtimeNanos();
            if (drawn != null) {
                drawn.countDown();
                drawn = null;
            }
        }
    }

    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        setTurnScreenOn(true);
        setShowWhenLocked(true);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(16,16,16,16);
        root.setOnApplyWindowInsetsListener((view, insets) -> {
            view.setPadding(16 + insets.getSystemWindowInsetLeft(), 16 + insets.getSystemWindowInsetTop(),
                    16 + insets.getSystemWindowInsetRight(), 16 + insets.getSystemWindowInsetBottom());
            return insets;
        });
        setContentView(root);
        TextView title = new TextView(this);
        title.setText("MotoEdge RT");
        title.setTextSize(24);
        root.addView(title);
        status = new TextView(this);
        status.setText("Video mẫu sẵn sàng. YOLO 640, CPU, replay 15 FPS.");
        root.addView(status);
        LinearLayout sources = row(root);
        sampleButton = button(sources, "Video mẫu", view -> { videoUri = null; status.setText("Đã chọn video giao thông Hà Nội."); });
        pickButton = button(sources, "Chọn video", view -> {
            Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
            intent.setType("video/*");
            intent.addCategory(Intent.CATEGORY_OPENABLE);
            startActivityForResult(intent, PICK_VIDEO);
        });
        mode = spinner(root, new String[]{"Dò mọi frame", "Dò mỗi 3 frame", "Lịch thích nghi"});
        LinearLayout options = row(root);
        classes = spinner(options, new String[]{"Xe máy", "Phương tiện"});
        axis = spinner(options, new String[]{"Vạch dọc", "Vạch ngang"});
        lineLabel = new TextView(this);
        lineLabel.setText("Vị trí vạch 50%");
        root.addView(lineLabel);
        linePosition = new SeekBar(this);
        linePosition.setMax(80);
        linePosition.setProgress(40);
        linePosition.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            public void onProgressChanged(SeekBar bar, int progress, boolean user) { lineLabel.setText("Vị trí vạch " + (progress+10) + "%"); }
            public void onStartTrackingTouch(SeekBar bar) {}
            public void onStopTrackingTouch(SeekBar bar) {}
        });
        root.addView(linePosition);
        LinearLayout actions = row(root);
        runButton = button(actions, "Chạy", view -> startRun());
        stopButton = button(actions, "Dừng", view -> stopRequested = true);
        stopButton.setEnabled(false);
        exportButton = button(actions, "Xuất log ZIP", view -> {
            Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
            intent.setType("application/zip");
            intent.putExtra(Intent.EXTRA_TITLE, "motoedge-logs.zip");
            startActivityForResult(intent, SAVE_LOGS);
        });
        exportButton.setEnabled(false);
        counts = new TextView(this);
        counts.setText("Qua vạch theo chiều + 0     Chiều − 0");
        root.addView(counts);
        preview = new Preview();
        root.addView(preview, new LinearLayout.LayoutParams(-1,0,1));
        TextView credit = new TextView(this);
        credit.setText("Video mẫu © Nick Nguyen · CC BY-SA 2.0 · Wikimedia Commons\nCPU baseline v0.3.0");
        credit.setTextSize(11);
        root.addView(credit);
        applyLaunchOptions(getIntent());
    }

    private void applyLaunchOptions(Intent intent) {
        if (running) return;
        String requestedMode = intent.getStringExtra("mode");
        if ("every".equals(requestedMode)) mode.setSelection(0);
        if ("periodic".equals(requestedMode)) mode.setSelection(1);
        if ("adaptive".equals(requestedMode)) mode.setSelection(2);
        pendingAutoPlay = intent.getBooleanExtra("autoplay", false);
        if (pendingAutoPlay && hasWindowFocus()) {
            pendingAutoPlay = false;
            runButton.post(this::startRun);
        }
    }

    @Override public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus && Build.VERSION.SDK_INT >= 30 && getWindow().getInsetsController() != null) {
            int appearance = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
                    | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
            getWindow().getInsetsController().setSystemBarsAppearance(appearance, appearance);
        }
        if (hasFocus && pendingAutoPlay && runButton != null) {
            pendingAutoPlay = false;
            runButton.post(this::startRun);
        }
    }

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        applyLaunchOptions(intent);
    }

    private LinearLayout row(LinearLayout root) {
        LinearLayout row = new LinearLayout(this);
        root.addView(row);
        return row;
    }

    private Button button(LinearLayout row, String text, View.OnClickListener listener) {
        Button button = new Button(this);
        button.setText(text);
        button.setOnClickListener(listener);
        row.addView(button, new LinearLayout.LayoutParams(0,-2,1));
        return button;
    }

    private Spinner spinner(LinearLayout parent, String[] values) {
        Spinner spinner = new Spinner(this);
        spinner.setAdapter(new ArrayAdapter<>(this, android.R.layout.simple_spinner_dropdown_item, values));
        parent.addView(spinner, new LinearLayout.LayoutParams(-1,-2));
        if (parent.getOrientation() == LinearLayout.HORIZONTAL) {
            spinner.setLayoutParams(new LinearLayout.LayoutParams(0,-2,1));
        }
        return spinner;
    }

    private void setRunning(boolean value) {
        running = value;
        for (View control : new View[]{runButton,pickButton,sampleButton,mode,classes,axis,linePosition}) control.setEnabled(!value);
        stopButton.setEnabled(value);
        exportButton.setEnabled(!value && completedRun != null);
    }

    private File copyAsset(String name) throws Exception {
        File file = new File(getFilesDir(), name);
        try (InputStream input = getAssets().open(name)) {
            Files.copy(input, file.toPath(), StandardCopyOption.REPLACE_EXISTING);
        }
        return file;
    }

    private String sha256(File file) throws Exception {
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        try (InputStream input = Files.newInputStream(file.toPath())) {
            byte[] bytes = new byte[8192];
            int count;
            while ((count = input.read(bytes)) != -1) digest.update(bytes,0,count);
        }
        StringBuilder value = new StringBuilder();
        for (byte item : digest.digest()) value.append(String.format(Locale.ROOT,"%02x",item & 255));
        return value.toString();
    }

    private void startRun() {
        if (running) return;
        String selectedMode = new String[]{"every","periodic","adaptive"}[mode.getSelectedItemPosition()];
        boolean motorcyclesOnly = classes.getSelectedItemPosition() == 0;
        Core.Counter counter = new Core.Counter(axis.getSelectedItemPosition() == 0, (linePosition.getProgress()+10)/100.0);
        Uri selectedVideo = videoUri;
        stopRequested = false;
        setRunning(true);
        counts.setText("Qua vạch theo chiều + 0     Chiều − 0");
        status.setText("Đang nạp model và chạy warm-up...");
        worker.submit(() -> processVideo(selectedVideo, selectedMode, motorcyclesOnly, counter));
    }

    private double[] gray(Bitmap source) {
        Bitmap small = Bitmap.createScaledBitmap(source,64,48,true);
        int[] pixels = new int[64*48];
        small.getPixels(pixels,0,64,0,0,64,48);
        double[] result = new double[pixels.length];
        for (int i = 0; i < pixels.length; i++) {
            result[i] = 0.299*Color.red(pixels[i]) + 0.587*Color.green(pixels[i]) + 0.114*Color.blue(pixels[i]);
        }
        if (small != source) small.recycle();
        return result;
    }

    private Bitmap overlay(Bitmap source, List<Core.Track> tracks, Core.Counter counter, String action) {
        Bitmap output = source.copy(Bitmap.Config.ARGB_8888,true);
        Canvas canvas = new Canvas(output);
        Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        paint.setStrokeWidth(2);
        paint.setStyle(Paint.Style.STROKE);
        paint.setColor(Color.CYAN);
        if (counter.vertical) {
            float x = (float) (counter.position * source.getWidth());
            canvas.drawLine(x,0,x,source.getHeight(),paint);
        } else {
            float y = (float) (counter.position * source.getHeight());
            canvas.drawLine(0,y,source.getWidth(),y,paint);
        }
        for (Core.Track track : tracks) {
            paint.setColor(track.observed ? Color.GREEN : Color.YELLOW);
            paint.setStyle(Paint.Style.STROKE);
            double[] b = track.box;
            canvas.drawRect((float)b[0],(float)b[1],(float)b[2],(float)b[3],paint);
            paint.setStyle(Paint.Style.FILL);
            paint.setTextSize(14);
            canvas.drawText("ID " + track.id + (track.observed ? "" : " predicted"),
                    Math.max(0,(float)b[0]),Math.max(35,(float)b[1]-3),paint);
        }
        paint.setStyle(Paint.Style.FILL);
        paint.setColor(Color.rgb(18,25,35));
        canvas.drawRect(0,0,source.getWidth(),24,paint);
        paint.setColor(Color.WHITE);
        paint.setTextSize(14);
        canvas.drawText(action + "  + " + counter.positive + " / - " + counter.negative,5,17,paint);
        return output;
    }

    private long render(Bitmap bitmap, String message, String countText) throws Exception {
        CountDownLatch drawn = new CountDownLatch(1);
        runOnUiThread(() -> {
            preview.drawn = drawn;
            preview.setImageBitmap(bitmap);
            status.setText(message);
            counts.setText(countText);
            preview.invalidate();
        });
        if (!drawn.await(2,TimeUnit.SECONDS)) throw new IllegalStateException("UI did not draw within 2 seconds");
        return preview.drawnAt;
    }

    private void processVideo(Uri inputUri, String selectedMode, boolean motorcyclesOnly, Core.Counter counter) {
        File run = new File(getExternalFilesDir("runs"), System.currentTimeMillis() + "-" + selectedMode);
        run.mkdirs();
        JSONObject summary = new JSONObject();
        try (MediaMetadataRetriever video = new MediaMetadataRetriever();
             Detector detector = new Detector(copyAsset("yolo26n.onnx").getPath());
             PrintWriter frames = new PrintWriter(new File(run,"frames.csv"),"UTF-8");
             PrintWriter events = new PrintWriter(new File(run,"events.csv"),"UTF-8")) {
            if (inputUri == null) video.setDataSource(copyAsset("hanoi.mp4").getPath());
            else video.setDataSource(this,inputUri);
            long durationMs = Long.parseLong(video.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION));
            int total = (int) Math.ceil(durationMs / 1000.0 * FPS);
            Bitmap first = video.getScaledFrameAtTime(0,MediaMetadataRetriever.OPTION_CLOSEST,640,640);
            if (first == null) throw new IllegalArgumentException("Could not decode the first video frame");
            summary.put("app_version",getPackageManager().getPackageInfo(getPackageName(),0).versionName);
            summary.put("soc",Build.VERSION.SDK_INT >= 31 ? Build.SOC_MODEL : Build.HARDWARE);
            summary.put("model_sha256",sha256(new File(getFilesDir(),"yolo26n.onnx")));
            summary.put("input_source",inputUri == null ? "bundled:hanoi.mp4" : "user_selected_video");
            if (inputUri == null) summary.put("input_sha256",sha256(new File(getFilesDir(),"hanoi.mp4")));
            summary.put("decoded_frame_size_wh",new org.json.JSONArray(new int[]{first.getWidth(),first.getHeight()}));
            summary.put("input_shape","1,3,640,640");
            summary.put("confidence_threshold",0.25);
            summary.put("nms_iou_threshold",0.5);
            summary.put("warmup_calls",3);
            summary.put("tracker","Greedy same-class IoU/center with constant-velocity prediction; observed crossings; once per ID per direction");
            for (int warmup = 0; warmup < 3; warmup++) detector.detect(first,motorcyclesOnly);
            first.recycle();
            frames.println("frame,action,inference_ms,service_ms,release_to_draw_ms,deadline_miss");
            events.println("timestamp_s,track_id,class_id,direction");
            Core.Tracker tracker = new Core.Tracker();
            double[] previous = null;
            List<Double> latencies = new ArrayList<>(), services = new ArrayList<>();
            int detectorCalls = 0, received = 0, dropped = 0, misses = 0, lastDetection = -100;
            double inferenceTotal = 0;
            long start = SystemClock.elapsedRealtimeNanos();
            for (int index = 0; index < total && !stopRequested; index++) {
                long release = start + index * PERIOD_NS;
                long wait = release - SystemClock.elapsedRealtimeNanos();
                if (wait > 0) TimeUnit.NANOSECONDS.sleep(wait);
                received++;
                long slotStart = SystemClock.elapsedRealtimeNanos();
                if (slotStart >= release + PERIOD_NS) {
                    dropped++;
                    misses++;
                    frames.println(index + ",drop,0,0,,1");
                    continue;
                }
                Bitmap frame = video.getScaledFrameAtTime(Math.round(index / FPS * 1e6),
                        MediaMetadataRetriever.OPTION_CLOSEST,640,640);
                if (frame == null) throw new IllegalStateException("Decode failed at frame " + index);
                double[] thumbnail = gray(frame);
                double motion = 0;
                if (previous != null) {
                    for (int i = 0; i < thumbnail.length; i++) motion += Math.abs(thumbnail[i]-previous[i]);
                    motion /= thumbnail.length;
                }
                previous = thumbnail;
                boolean detect = Core.shouldDetect(selectedMode,index,lastDetection,motion,tracker.tracks,
                        counter,frame.getWidth(),frame.getHeight());
                List<Core.Detection> detections = null;
                double inferenceMs = 0;
                if (detect) {
                    detections = detector.detect(frame,motorcyclesOnly);
                    inferenceMs = detector.inferenceMs;
                    inferenceTotal += inferenceMs;
                    detectorCalls++;
                    lastDetection = index;
                }
                List<Core.Track> tracks = tracker.update(detections,index / FPS);
                for (String event : counter.update(tracks,frame.getWidth(),frame.getHeight(),index / FPS)) events.println(event);
                String action = detect ? "DETECT" : "PREDICT";
                Bitmap output = overlay(frame,tracks,counter,action);
                frame.recycle();
                long ready = render(output, String.format(Locale.US,"%s   Frame %d/%d   Trễ %d   Bỏ %d",selectedMode,index+1,total,misses,dropped),
                        "Qua vạch theo chiều + " + counter.positive + "     Chiều − " + counter.negative);
                double latency = (ready-release)/1e6, service = (ready-slotStart)/1e6;
                boolean late = ready > release+PERIOD_NS;
                if (late) misses++;
                latencies.add(latency);
                services.add(service);
                frames.printf(Locale.US,"%d,%s,%.4f,%.4f,%.4f,%d%n",index,action.toLowerCase(Locale.ROOT),inferenceMs,service,latency,late?1:0);
            }
            double wallSeconds = (SystemClock.elapsedRealtimeNanos()-start)/1e9;
            Collections.sort(latencies);
            double serviceSum = 0;
            for (double service : services) serviceSum += service;
            summary.put("status",stopRequested?"cancelled":"complete");
            summary.put("mode",selectedMode);
            summary.put("runtime","ONNX Runtime Android 1.32.0 CPU, 4 intra-op threads");
            summary.put("device",Build.MANUFACTURER + " " + Build.MODEL);
            summary.put("android",Build.VERSION.RELEASE);
            summary.put("hardware",Build.HARDWARE);
            summary.put("replay_fps",FPS);
            summary.put("frames_received",received);
            summary.put("frames_processed",received-dropped);
            summary.put("frames_dropped",dropped);
            summary.put("detector_calls",detectorCalls);
            summary.put("total_detector_ms",inferenceTotal);
            summary.put("mean_inference_ms",detectorCalls==0?JSONObject.NULL:inferenceTotal/detectorCalls);
            summary.put("deadline_miss_fraction",received==0?JSONObject.NULL:(double)misses/received);
            summary.put("p95_release_to_draw_ms",latencies.isEmpty()?JSONObject.NULL:latencies.get((int)Math.ceil(latencies.size()*0.95)-1));
            summary.put("processing_fps",serviceSum==0?JSONObject.NULL:services.size()*1000/serviceSum);
            summary.put("delivered_fps_wall",wallSeconds==0?JSONObject.NULL:services.size()/wallSeconds);
            summary.put("positive_count",counter.positive);
            summary.put("negative_count",counter.negative);
            summary.put("line_axis",counter.vertical?"vertical":"horizontal");
            summary.put("line_position",counter.position);
            summary.put("classes",motorcyclesOnly?"motorcycle":"vehicles");
            summary.put("timing_scope","Paced 15 FPS. Warm-up 3 calls. Latency includes decode through ImageView.onDraw completion. p95 includes processed slots, drop fraction includes all received slots. Network stream excluded.");
            completedRun = run;
        } catch (Exception error) {
            try {
                summary.put("status",stopRequested?"cancelled":"error");
                summary.put("error",error.toString());
            } catch (Exception ignored) { }
        } finally {
            try (PrintWriter file = new PrintWriter(new File(run,"summary.json"),"UTF-8")) {
                file.print(summary.toString(2));
            } catch (Exception error) { android.util.Log.e("MotoEdgeRT","Cannot save summary",error); }
            String state = summary.optString("status");
            android.util.Log.i("MotoEdgeRT",summary.toString());
            runOnUiThread(() -> {
                setRunning(false);
                String result = "complete".equals(state) ? "Hoàn thành" : "cancelled".equals(state) ? "Đã dừng" : "Lỗi " + summary.optString("error");
                if ("complete".equals(state)) {
                    status.setText(String.format(Locale.getDefault(),
                            "Hoàn thành\nInference %.1f ms, đầu ra %.2f FPS, p95 %.1f ms",
                            summary.optDouble("mean_inference_ms"), summary.optDouble("delivered_fps_wall"),
                            summary.optDouble("p95_release_to_draw_ms")));
                } else {
                    status.setText(result);
                }
            });
        }
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request,result,data);
        if (result != RESULT_OK || data == null || data.getData() == null) return;
        if (request == PICK_VIDEO) {
            videoUri = data.getData();
            status.setText("Đã chọn video. Thiết lập vạch rồi bấm Chạy.");
        }
        if (request == SAVE_LOGS && completedRun != null) {
            Uri destination = data.getData();
            File source = completedRun;
            worker.submit(() -> {
                try (OutputStream stream = getContentResolver().openOutputStream(destination);
                     ZipOutputStream zip = new ZipOutputStream(stream)) {
                    for (String name : new String[]{"frames.csv","events.csv","summary.json"}) {
                        zip.putNextEntry(new ZipEntry(name));
                        Files.copy(new File(source,name).toPath(),zip);
                        zip.closeEntry();
                    }
                    runOnUiThread(() -> status.setText("Đã xuất log ZIP."));
                } catch (Exception error) {
                    runOnUiThread(() -> status.setText("Xuất log thất bại " + error));
                }
            });
        }
    }

    @Override public void onDestroy() {
        stopRequested = true;
        worker.shutdownNow();
        super.onDestroy();
    }
}
