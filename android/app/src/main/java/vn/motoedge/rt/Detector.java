package vn.motoedge.rt;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Rect;
import java.nio.FloatBuffer;
import java.util.Collections;
import java.util.List;
import ai.onnxruntime.OnnxTensor;
import ai.onnxruntime.OrtEnvironment;
import ai.onnxruntime.OrtSession;
import ai.onnxruntime.TensorInfo;

public final class Detector implements AutoCloseable {
    private final OrtEnvironment environment = OrtEnvironment.getEnvironment();
    private final OrtSession session;
    private final String inputName;
    private final int inputWidth, inputHeight;
    private final Bitmap canvasBitmap;
    private final Canvas canvas;
    private final Paint paint = new Paint(Paint.FILTER_BITMAP_FLAG);
    private final int[] pixels;
    private final float[] input;
    public double inferenceMs;

    public Detector(String modelPath) throws Exception {
        try (OrtSession.SessionOptions options = new OrtSession.SessionOptions()) {
            options.setIntraOpNumThreads(4);
            session = environment.createSession(modelPath, options);
        }
        inputName = session.getInputNames().iterator().next();
        long[] shape = ((TensorInfo) session.getInputInfo().get(inputName).getInfo()).getShape();
        if (shape.length != 4 || shape[0] != 1 || shape[1] != 3 || shape[2] <= 0 || shape[3] <= 0) {
            session.close();
            throw new IllegalArgumentException("Expected static input [1,3,H,W]");
        }
        inputHeight = (int) shape[2];
        inputWidth = (int) shape[3];
        canvasBitmap = Bitmap.createBitmap(inputWidth, inputHeight, Bitmap.Config.ARGB_8888);
        canvas = new Canvas(canvasBitmap);
        pixels = new int[inputWidth * inputHeight];
        input = new float[pixels.length * 3];
    }

    public List<Core.Detection> detect(Bitmap source, boolean motorcyclesOnly) throws Exception {
        int width = source.getWidth(), height = source.getHeight();
        double ratio = Math.min((double) inputWidth / width, (double) inputHeight / height);
        int resizedWidth = (int) Math.rint(width * ratio), resizedHeight = (int) Math.rint(height * ratio);
        int left = (inputWidth - resizedWidth) / 2, top = (inputHeight - resizedHeight) / 2;
        canvas.drawColor(Color.rgb(114,114,114));
        canvas.drawBitmap(source, null, new Rect(left, top, left + resizedWidth, top + resizedHeight), paint);
        canvasBitmap.getPixels(pixels, 0, inputWidth, 0, 0, inputWidth, inputHeight);
        for (int i = 0; i < pixels.length; i++) {
            input[i] = Color.red(pixels[i]) / 255f;
            input[pixels.length + i] = Color.green(pixels[i]) / 255f;
            input[2 * pixels.length + i] = Color.blue(pixels[i]) / 255f;
        }
        try (OnnxTensor tensor = OnnxTensor.createTensor(environment, FloatBuffer.wrap(input),
                    new long[]{1,3,inputHeight,inputWidth})) {
            long started = System.nanoTime();
            try (OrtSession.Result result = session.run(Collections.singletonMap(inputName, tensor))) {
                inferenceMs = (System.nanoTime() - started) / 1e6;
                OnnxTensor output = (OnnxTensor) result.get(0);
                long[] shape = output.getInfo().getShape();
                if (shape.length != 3 || shape[0] != 1 || shape[1] != 84) {
                    throw new IllegalArgumentException("Expected output [1,84,N]");
                }
                FloatBuffer buffer = output.getFloatBuffer();
                float[] raw = new float[buffer.remaining()];
                buffer.get(raw);
                return Core.decode(raw, (int) shape[2], width, height, left, top,
                        (double) resizedWidth/width, (double) resizedHeight/height, motorcyclesOnly);
            }
        }
    }

    @Override public void close() throws Exception {
        session.close();
        canvasBitmap.recycle();
    }
}
