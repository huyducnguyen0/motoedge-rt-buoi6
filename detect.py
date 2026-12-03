"""Bài 1 của MotoEdge RT: đọc ảnh, chạy ONNX và lưu kết quả để kiểm tra."""

import argparse
import hashlib
import json
import platform
from collections import Counter
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np
import onnxruntime as ort


PROJECT_DIR = Path(__file__).resolve().parent
MODEL_PATH = PROJECT_DIR / "models" / "yolo26n.onnx"
if not MODEL_PATH.is_file():
    MODEL_PATH = PROJECT_DIR.parent / "yolo26n.onnx"
COCO_NAMES = (
    "person", "bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck",
    "boat", "traffic light", "fire hydrant", "stop sign", "parking meter", "bench",
    "bird", "cat", "dog", "horse", "sheep", "cow", "elephant", "bear", "zebra",
    "giraffe", "backpack", "umbrella", "handbag", "tie", "suitcase", "frisbee",
    "skis", "snowboard", "sports ball", "kite", "baseball bat", "baseball glove",
    "skateboard", "surfboard", "tennis racket", "bottle", "wine glass", "cup",
    "fork", "knife", "spoon", "bowl", "banana", "apple", "sandwich", "orange",
    "broccoli", "carrot", "hot dog", "pizza", "donut", "cake", "chair", "couch",
    "potted plant", "bed", "dining table", "toilet", "tv", "laptop", "mouse",
    "remote", "keyboard", "cell phone", "microwave", "oven", "toaster", "sink",
    "refrigerator", "book", "clock", "vase", "scissors", "teddy bear", "hair drier",
    "toothbrush",
)
VEHICLE_CLASSES = {1, 2, 3, 5, 6, 7}


def preprocess(image_bgr, input_size):
    """Giữ tỉ lệ ảnh, thêm viền xám và đổi BGR/HWC thành RGB/NCHW float32."""
    height, width = image_bgr.shape[:2]
    input_height, input_width = input_size
    ratio = min(input_width / width, input_height / height)
    resized_width = round(width * ratio)
    resized_height = round(height * ratio)
    left = (input_width - resized_width) // 2
    top = (input_height - resized_height) // 2
    image_rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
    resized = cv2.resize(image_rgb, (resized_width, resized_height))
    padded = np.full((input_height, input_width, 3), 114, dtype=np.uint8)
    padded[top:top + resized_height, left:left + resized_width] = resized
    tensor = np.ascontiguousarray(padded.transpose(2, 0, 1)[None], dtype=np.float32)
    tensor /= 255.0
    # Lưu kích thước đã làm tròn để map ngược đúng cả ảnh có số pixel lẻ.
    transform = (left, top, resized_width / width, resized_height / height)
    return tensor, padded, transform


def postprocess(raw, image_shape, transform, confidence=0.25, iou=0.50):
    """Giải mã output (1,84,N), lọc điểm và áp dụng NMS riêng từng lớp COCO."""
    if raw.ndim != 3 or raw.shape[0] != 1 or raw.shape[1] != 84:
        raise ValueError(f"Cần output dạng (1,84,N), nhận được {raw.shape}.")
    if not np.isfinite(raw).all():
        raise ValueError("Output model chứa giá trị NaN hoặc vô cực.")
    rows = raw[0].T
    class_ids = rows[:, 4:].argmax(axis=1)
    scores = rows[np.arange(len(rows)), class_ids + 4]
    mask = scores >= confidence
    boxes = rows[mask, :4].copy()
    class_ids = class_ids[mask]
    scores = scores[mask]
    # Model trả tâm x,y và rộng,cao. OpenCV NMS cần góc trái x,y và rộng,cao.
    boxes[:, :2] -= boxes[:, 2:] / 2
    keep = []
    for class_id in np.unique(class_ids):
        indices = np.flatnonzero(class_ids == class_id)
        selected = cv2.dnn.NMSBoxes(
            boxes[indices].tolist(), scores[indices].tolist(), confidence, iou,
        )
        keep.extend(indices[np.asarray(selected, dtype=int).reshape(-1)].tolist())
    keep.sort(key=lambda index: float(scores[index]), reverse=True)

    left, top, scale_x, scale_y = transform
    height, width = image_shape[:2]
    detections = []
    for index in keep:
        x, y, box_width, box_height = boxes[index]
        xyxy = [
            float(np.clip((x - left) / scale_x, 0, width)),
            float(np.clip((y - top) / scale_y, 0, height)),
            float(np.clip((x + box_width - left) / scale_x, 0, width)),
            float(np.clip((y + box_height - top) / scale_y, 0, height)),
        ]
        if xyxy[0] >= xyxy[2] or xyxy[1] >= xyxy[3]:
            continue
        class_id = int(class_ids[index])
        detections.append({
            "class_id": class_id,
            "label": COCO_NAMES[class_id],
            "confidence": float(scores[index]),
            "bbox_xyxy_pixels": xyxy,
        })
    debug = {"raw_candidates": len(rows), "after_confidence": int(mask.sum())}
    return detections, debug


def annotate(image, detections):
    """Đánh số khung cho dễ đối chiếu với JSON. Số này chỉ có ý nghĩa trong ảnh."""
    output = image.copy()
    height, width = image.shape[:2]
    font_scale = max(0.55, width / 2000)
    thickness = max(2, round(width / 700))
    for number, detection in enumerate(detections, start=1):
        x1, y1, x2, y2 = map(round, detection["bbox_xyxy_pixels"])
        color = (40, 220, 255) if detection["class_id"] == 3 else (255, 220, 60)
        cv2.rectangle(output, (x1, y1), (x2, y2), color, thickness)
        label = f"#{number} {detection['label']} {detection['confidence']:.2f}"
        (text_width, text_height), baseline = cv2.getTextSize(
            label, cv2.FONT_HERSHEY_SIMPLEX, font_scale, thickness,
        )
        label_x = max(0, min(x1, width - text_width - 12))
        label_y = max(text_height + 12, min(y1 - 8, height - baseline - 8))
        cv2.rectangle(
            output, (label_x, label_y - text_height - 8),
            (label_x + text_width + 12, label_y + baseline + 4), color, -1,
        )
        cv2.putText(output, label, (label_x + 6, label_y), cv2.FONT_HERSHEY_SIMPLEX,
                    font_scale, (20, 20, 20), thickness, cv2.LINE_AA)
    return output


def save_image(path, image):
    success, encoded = cv2.imencode(path.suffix, image)
    if not success:
        raise OSError(f"Mã hóa ảnh thất bại: {path}")
    encoded.tofile(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, default=MODEL_PATH)
    parser.add_argument("--input", type=Path, default=PROJECT_DIR / "data" / "street.jpg")
    parser.add_argument("--output-dir", type=Path, default=PROJECT_DIR / "outputs" / "lesson-01")
    parser.add_argument("--confidence", type=float, default=0.25)
    parser.add_argument("--iou", type=float, default=0.50)
    parser.add_argument("--classes", choices=("all", "vehicles", "motorcycle"), default="vehicles")
    args = parser.parse_args()
    if not 0 < args.confidence <= 1 or not 0 < args.iou <= 1:
        parser.error("confidence và iou phải lớn hơn 0 và nhỏ hơn hoặc bằng 1.")
    if not args.model.is_file() or not args.input.is_file():
        parser.error("Thiếu file model hoặc ảnh đầu vào. Kiểm tra --model và --input.")
    image = cv2.imdecode(np.fromfile(args.input, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        parser.error(f"Không giải mã được ảnh {args.input}.")

    session = ort.InferenceSession(str(args.model), providers=["CPUExecutionProvider"])
    model_input = session.get_inputs()[0]
    shape = model_input.shape
    if len(shape) != 4 or shape[:2] != [1, 3] or not all(isinstance(v, int) and v > 0 for v in shape[2:]):
        parser.error(f"Bài thực hành cần model input tĩnh NCHW [1,3,H,W], nhận {shape}.")
    if model_input.type != "tensor(float)":
        parser.error(f"Bài thực hành cần input float32, nhận {model_input.type}.")

    start = perf_counter()
    tensor, padded, transform = preprocess(image, shape[2:])
    prepared = perf_counter()
    raw = session.run(None, {model_input.name: tensor})[0]
    inferred = perf_counter()
    detections, debug = postprocess(raw, image.shape, transform, args.confidence, args.iou)
    decoded = perf_counter()
    allowed = {"all": set(range(80)), "vehicles": VEHICLE_CLASSES, "motorcycle": {3}}
    displayed = [d for d in detections if d["class_id"] in allowed[args.classes]]
    for number, detection in enumerate(displayed, start=1):
        detection["box_number"] = number

    # Số đo dưới đây là một lượt CPU, phục vụ quan sát đường đi của dữ liệu.
    result = {
        "model": str(args.model.resolve()),
        "model_sha256": hashlib.sha256(args.model.read_bytes()).hexdigest(),
        "input_image": str(args.input.resolve()),
        "source_size_wh": [image.shape[1], image.shape[0]],
        "platform": platform.platform(),
        "runtime": f"ONNX Runtime {ort.__version__}",
        "providers": session.get_providers(),
        "input_shape": list(tensor.shape),
        "raw_output_shape": list(raw.shape),
        "confidence_threshold": args.confidence,
        "nms_iou_threshold": args.iou,
        "display_classes": args.classes,
        "decode_debug": debug,
        "all_counts": dict(Counter(d["label"] for d in detections)),
        "displayed_counts": dict(Counter(d["label"] for d in displayed)),
        "single_run_timing_ms": {
            "preprocess": (prepared - start) * 1000,
            "inference": (inferred - prepared) * 1000,
            "postprocess": (decoded - inferred) * 1000,
        },
        "timing_scope": "One CPU call, including its first-run overhead. Excludes model load, image decode, drawing and saving.",
        "detections": detections,
        "displayed_detections": displayed,
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    save_image(args.output_dir / "detections.jpg", annotate(image, displayed))
    save_image(args.output_dir / "model-input.jpg", cv2.cvtColor(padded, cv2.COLOR_RGB2BGR))
    np.save(args.output_dir / "raw-output.npy", raw)
    (args.output_dir / "results.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    print(f"Input {list(tensor.shape)} -> output {list(raw.shape)}")
    print(f"Raw {debug['raw_candidates']} -> confidence {debug['after_confidence']} -> NMS {len(detections)}")
    print(f"Displayed ({args.classes}): {result['displayed_counts']}")
    print(f"Results: {args.output_dir.resolve()}")


if __name__ == "__main__":
    main()
