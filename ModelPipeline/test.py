import os

import cv2
import torch
import timm
from torchvision import transforms
from ultralytics import YOLOE

# Set VIDEO_SOURCE to a camera index ("0") or an ESP32-CAM stream URL, e.g.
# VIDEO_SOURCE="http://192.168.1.50:81/stream".
source_setting = os.getenv("VIDEO_SOURCE", "0").strip()
SOURCE = int(source_setting) if source_setting.isdigit() else source_setting
# YOLOE is open vocabulary, but it still needs concrete text prompts. Include
# common webcam test objects as well as the intended production items.
CLASSES = [
    "box", "cardboard box", "white box", "package", "carton",
    "pen", "blue pen", "screwdriver", "computer mouse",
    "bottle", "cup", "book", "cell phone", "keyboard", "remote control",
    "scissors", "tool", "product",
]
BATCH_SIZE = 5
SIM_THRESHOLD = 0.80
DETECTION_THRESHOLD = 0.05

device = "cuda" if torch.cuda.is_available() else "cpu"

detector = YOLOE("yoloe-11s-seg.pt")
detector.set_classes(CLASSES, detector.get_text_pe(CLASSES))

embedder = timm.create_model(
    "vit_small_patch14_dinov2.lvd142m", pretrained=True, num_classes=0
).to(device).eval()

preprocess = transforms.Compose([
    transforms.ToPILImage(),
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(mean=(0.485, 0.456, 0.406), std=(0.229, 0.224, 0.225)),
])

@torch.no_grad()
def get_embedding(crop_bgr):
    rgb = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2RGB)
    tensor = preprocess(rgb).unsqueeze(0).to(device)
    emb = embedder(tensor)
    return torch.nn.functional.normalize(emb, dim=-1)

cap = cv2.VideoCapture(SOURCE)
if not cap.isOpened():
    raise RuntimeError(
        f"Could not open video source {SOURCE!r}. Check that a webcam is connected "
        "and available to this process, or set SOURCE to a valid stream URL."
    )

golden_emb = None
prev_x = {}
counted_ids = set()
batch_count = 0
reject_count = 0
batch_id = 1
last_event = "Press 'r' with a good product in frame to register Golden Sample"

while cap.isOpened():
    ret, frame = cap.read()
    if not ret or frame is None:
        raise RuntimeError(
            f"Video source {SOURCE!r} opened but returned no frames. "
            "Check the webcam connection or stream URL."
        )

    h, w = frame.shape[:2]
    line_x = w // 2

    results = detector.track(frame, persist=True, conf=DETECTION_THRESHOLD, verbose=False)[0]
    cv2.line(frame, (line_x, 0), (line_x, h), (255, 255, 0), 2)

    register_crop = None
    detection_count = len(results.boxes) if results.boxes is not None else 0

    if results.boxes is not None and len(results.boxes) > 0:
        boxes = results.boxes.xyxy.cpu().numpy().astype(int)
        class_ids = results.boxes.cls.cpu().numpy().astype(int)
        confidences = results.boxes.conf.cpu().numpy()
        ids = (results.boxes.id.cpu().numpy().astype(int)
               if results.boxes.id is not None
               else [-1] * len(boxes)
               )

        for box, class_id, confidence, track_id in zip(boxes, class_ids, confidences, ids):
            x1, y1, x2, y2 = max(0, box[0]), max(0, box[1]), min(w, box[2]), min(h, box[3])
            if (x2 - x1) < 20 or (y2 - y1) < 20:
                continue

            crop = frame[y1:y2, x1:x2]
            cx = (x1 + x2) // 2

            if register_crop is None:
                register_crop = crop

            color = (255, 165, 0)
            class_name = results.names.get(int(class_id), str(class_id))
            label = f"{class_name} {confidence:.2f} | ID {track_id} | {x2-x1}x{y2-y1}px"

            if golden_emb is not None:
                sim = torch.mm(golden_emb, get_embedding(crop).T).item()
                is_pass = sim >= SIM_THRESHOLD
                color = (0, 255, 0) if is_pass else (0, 0, 255)
                label = f"{class_name} {confidence:.2f} | {'PASS' if is_pass else 'FAIL'} ({sim:.2f})"

                if track_id in prev_x and track_id not in counted_ids:
                    crossed = (prev_x[track_id] < line_x <= cx) or (prev_x[track_id] > line_x >= cx)
                    if crossed:
                        counted_ids.add(track_id)
                        if is_pass:
                            batch_count += 1
                            last_event = f"PASS: ID {track_id} (Batch #{batch_id}: {batch_count}/{BATCH_SIZE})"
                            if batch_count >= BATCH_SIZE:
                                last_event = f"BATCH #{batch_id} READY -> TRIGGER PACK & LABEL"
                                print(f"[SERIAL -> ESP32] B (Batch #{batch_id} Complete)")
                                batch_id += 1
                                batch_count = 0
                        else:
                            reject_count += 1
                            last_event = f"REJECT: ID {track_id} (sim={sim:.2f})"
                            print(f"[SERIAL -> ESP32] R (Reject ID {track_id})")

            prev_x[track_id] = cx
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            cv2.putText(frame, label, (x1, max(20, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)

    cv2.rectangle(frame, (0, 0), (w, 65), (20, 20, 20), -1)
    hud = f"Batch #{batch_id}: {batch_count}/{BATCH_SIZE} | Rejected: {reject_count} | Thresh: {SIM_THRESHOLD:.2f}"
    cv2.putText(frame, hud, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2)
    detection_status = f"Detections: {detection_count} (min conf {DETECTION_THRESHOLD:.2f})"
    cv2.putText(frame, detection_status, (10, 52), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 0), 1)
    cv2.putText(frame, last_event, (10, h - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 1)

    cv2.imshow("Conveyor QA Prototype", frame)

    key = cv2.waitKey(1) & 0xFF
    if key == ord("r") and register_crop is not None:
        golden_emb = get_embedding(register_crop)
        counted_ids.clear()
        last_event = "Golden Sample Registered (Changeover Complete)"
    elif key == ord("+") or key == ord("="):
        SIM_THRESHOLD = min(0.99, SIM_THRESHOLD + 0.02)
    elif key == ord("-"):
        SIM_THRESHOLD = max(0.50, SIM_THRESHOLD - 0.02)
    elif key == ord("c"):
        batch_count = 0
        reject_count = 0
        counted_ids.clear()
        last_event = "Counters Reset"
    elif key == ord("q"):
        break

cap.release()
cv2.destroyAllWindows()
