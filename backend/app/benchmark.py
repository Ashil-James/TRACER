"""Offline evaluation of finalized tracks on explicitly labeled source frames."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

import numpy as np
from scipy.optimize import linear_sum_assignment


def group(rows):
    frames = defaultdict(dict)
    for frame, label, identity, *box in rows:
        if (len(box) != 4 or not np.isfinite(box).all() or box[2] <= box[0] or box[3] <= box[1]
                or not isinstance(frame, int) or frame < 0):
            raise ValueError(f"Invalid frame or XYXY box at {frame}")
        key = (label, identity)
        if key in frames[frame]:
            raise ValueError(f"Duplicate ID at {frame}: {key}")
        frames[frame][key] = box
    return frames


def iou(a, b):
    w = max(0, min(a[2], b[2])-max(a[0], b[0]))
    h = max(0, min(a[3], b[3])-max(a[1], b[1]))
    area = lambda x: (x[2]-x[0])*(x[3]-x[1])
    return w*h / (area(a)+area(b)-w*h)


def ratio(a, b):
    return a / b if b else None


def assignment(scores):
    rows, cols = linear_sum_assignment(scores, maximize=True)
    return [(i, j) for i, j in zip(rows, cols) if scores[i, j] > 0]


def metrics(frames, truth, predictions, detection_only=False):
    gt = Counter(k for f in frames for k in truth[f])
    pred = Counter(k for f in frames for k in predictions[f])
    total, detected = sum(gt.values()), sum(pred.values())
    gid = {k: i for i, k in enumerate(gt)}
    pid = {k: i for i, k in enumerate(pred)}
    potential = np.zeros((0, 0) if detection_only else (len(gt), len(pred)))
    eligible = np.zeros_like(potential)
    matches, last, owners = [], {}, defaultdict(set)
    tp = switches = 0
    for f in frames:
        a, b = truth[f], predictions[f]
        if not a or not b:
            continue
        similarity = np.array([[iou(a[x], b[y]) if x[0] == y[0] else 0.
                                for y in b] for x in a])
        selected = assignment(np.where(similarity >= .5, min(similarity.shape) + similarity, 0))
        if detection_only:
            tp += len(selected)
            continue
        ids = np.ix_([gid[x] for x in a], [pid[y] for y in b])
        union = similarity.sum(0) + similarity.sum(1)[:, None] - similarity
        potential[ids] += similarity / np.maximum(union, 1e-12)
        eligible[ids] += similarity >= .5
        matches.append((ids, similarity))
        for i, j in selected:
            x, y = ids[0][i, 0], ids[1][0, j]
            tp += 1
            switches += int(x in last and last[x] != y)
            last[x] = y
            owners[y].add(x)
    if detection_only:
        return dict(truth=total, predicted=detected, true_positives=tp,
                    precision=ratio(tp, detected), recall=ratio(tp, total))
    idtp = sum(eligible[i, j] for i, j in assignment(eligible))
    # HOTA global alignment, then association IoU at each localization threshold.
    counts = np.array(list(gt.values()))[:, None] + np.array(list(pred.values()))
    alignment = potential / np.maximum(counts - potential, 1e-12)
    hota = []
    for alpha in range(5, 100, 5):
        pairs = np.zeros_like(potential)
        for ids, similarity in matches:
            for i, j in assignment(alignment[ids] * similarity):
                if similarity[i, j] >= alpha / 100:
                    pairs[ids[0][i, 0], ids[1][0, j]] += 1
        weighted = (pairs**2 / np.maximum(counts-pairs, 1)).sum()
        hota.append(np.sqrt(weighted / max(1, total+detected-pairs.sum())))
    return dict(truth=total, predicted=detected, true_positives=tp,
                precision=ratio(tp, detected), recall=ratio(tp, total),
                idf1=ratio(2*idtp, total+detected),
                hota=float(np.mean(hota)) if total+detected else None,
                id_switches=switches, possible_merges=sum(len(v)>1 for v in owners.values()),
                unique_count_error=abs(len(gt)-len(pred)),
                relative_count_error=ratio(abs(len(gt)-len(pred)), len(gt)))


def evaluate(labels, output, detection_only=False):
    frames = sorted(set(labels["frames"]))
    if not frames or any(not isinstance(f, int) or f < 0 for f in frames):
        raise ValueError("Specify labeled source frames including empty scenes")
    truth, preds = group(labels["boxes"]), group(output["boxes"])
    if set(truth) - set(frames):
        raise ValueError("Ground truth outside labeled frames")
    result = metrics(frames, truth, preds, detection_only)
    classes = {k[0] for data in (truth, preds) for f in frames for k in data[f]}
    def subset(data, label):
        return {f: {k: v for k, v in data[f].items() if k[0] == label} for f in frames}
    result["classes"] = {c: metrics(frames, subset(truth,c), subset(preds,c), detection_only) for c in sorted(classes)}
    if "crossings" in labels and not detection_only:
        a, b = labels["crossings"], output["crossings"]
        scores = np.zeros((len(a), len(b)))
        for i, (sec, zone, direction, label) in enumerate(a):
            for j, (t, z, d, name) in enumerate(b):
                if (zone, direction, label) == (z, d, name) and abs(sec-t) <= 1:
                    scores[i,j] = 1
        result["crossing_f1"] = ratio(2*len(assignment(scores)), len(a)+len(b))
    return result


def evaluate_detector(labels, path, detector=None):
    """Score raw detections on annotated frames, independently of tracking and motion gating."""
    import cv2
    if detector is None:
        from app.services.events.pipeline import VideoProcessingPipeline
        detector = VideoProcessingPipeline().detector
    from app.core.config import get_settings
    cfg = get_settings()
    threshold = max(cfg.track_activation_threshold, cfg.yolo_confidence_threshold)
    cap = cv2.VideoCapture(str(path))
    wanted = set(labels["frames"])
    boxes = []
    try:
        index = 0
        while wanted:
            if not cap.grab():
                raise ValueError(f"Video ended before labeled frame {min(wanted)}")
            if index in wanted:
                ok, image = cap.retrieve()
                if not ok:
                    raise ValueError(f"Could not decode frame {index}")
                for item in detector.detect(image).items:
                    if item.confidence >= threshold:
                        boxes.append([index, item.class_name, len(boxes), *item.bbox_xyxy])
                wanted.remove(index)
            index += 1
    finally:
        cap.release()
    return dict(evaluate(labels, {"boxes": boxes}, detection_only=True), threshold=threshold)


def export(session):
    from app.database.connection import get_connection
    from app.database.repositories.tracks_repo import list_segments
    with get_connection() as conn:
        job = conn.execute("SELECT coverage FROM processing_jobs WHERE session_id=%s AND status='completed'",
                           (session,)).fetchone()
        if not job or not job["coverage"]:
            raise ValueError("Expected a completed session with source frame metadata")
        events = conn.execute("""SELECT video_offset_start_sec, zone_name, event_type, detected_objects[1] AS label
            FROM events WHERE session_id=%s AND event_type IN ('entry','exit')""", (session,)).fetchall()
    return dict(boxes=[[obs[0], row["class_name"], row["local_track_id"], *sample[1:]]
                       for row in list_segments(session)
                       for obs, sample in zip(row["observations"], row["samples"], strict=True)],
                crossings=[[float(e["video_offset_start_sec"]), e["zone_name"], e["event_type"], e["label"]]
                           for e in events])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("labels", type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--predictions", type=Path)
    source.add_argument("--session")
    source.add_argument("--video", type=Path)
    args = parser.parse_args()
    labels = json.loads(args.labels.read_text())
    if args.video:
        result = evaluate_detector(labels, args.video)
    else:
        predicted = export(args.session) if args.session else json.loads(args.predictions.read_text())
        result = evaluate(labels, predicted)
    print(json.dumps(result, indent=2, allow_nan=False))
