"""Compare human-reviewed video operations with a closed Quest capture."""

import argparse
import math
from collections import defaultdict
from hashlib import sha256
from pathlib import Path

from empirical_vr_evaluation import file_hash
from unity_observation_pipeline import encode, has_automation_markers, load_json, read_observations


ACTIONS = {"grab", "release", "attach", "detach"}


def seconds(value):
    return type(value) in (int, float) and math.isfinite(value)


def clock_alignment(reference):
    tolerance = reference.get("tolerance_s")
    if not seconds(tolerance) or tolerance < 0 or not reference.get("alignment_basis"):
        raise ValueError("Provide an alignment basis and a nonnegative matching tolerance")
    anchors = reference.get("clock_anchors")
    offset = reference.get("capture_minus_video_s")
    if anchors is None:
        if not seconds(offset):
            raise ValueError("Provide a clock offset or clock anchors")
        return 1, offset
    if offset is not None or not isinstance(anchors, list) or len(anchors) < 2:
        raise ValueError("Provide at least two clock anchors without an explicit offset")
    pairs = []
    for anchor in anchors:
        if not isinstance(anchor, dict):
            raise ValueError("Clock anchors must contain video_s and capture_s")
        video, capture = anchor.get("video_s"), anchor.get("capture_s")
        if (not seconds(video) or not seconds(capture) or min(video, capture) < 0
                or (pairs and (video <= pairs[-1][0] or capture <= pairs[-1][1]))):
            raise ValueError("Clock anchors must increase in both clocks")
        pairs.append((video, capture))
    first_video, first_capture = pairs[0]
    last_video, last_capture = pairs[-1]
    rate = (last_capture - first_capture) / (last_video - first_video)
    offset = first_capture - rate * first_video
    if not seconds(rate) or rate <= 0 or not seconds(offset):
        raise ValueError("Invalid clock alignment")
    if any(abs(rate * video + offset - capture) > tolerance for video, capture in pairs[1:-1]):
        raise ValueError("Interior clock anchors disagree with the alignment beyond tolerance")
    return rate, offset


def evaluate(records, reference):
    if (not records or records[-1]["kind"] != "session_end"
            or records[0]["execution_mode"] != "unity_runtime_unverified" or has_automation_markers(records)):
        raise ValueError("Expected a closed normal Unity capture")
    if (reference.get("schema") != "quest-video-operations/1" or reference.get("review_status") != "reviewed"
            or reference.get("blinded_to_token_outputs") is not True or not reference.get("reviewer_id")):
        raise ValueError("A reviewed reference prepared without receiver outputs is required")
    if any(reference.get(key) != records[0][key] for key in ("session_id", "clock_id")):
        raise ValueError("Reference timing does not match the capture")
    rate, offset = clock_alignment(reference)
    tolerance = reference["tolerance_s"]
    anchors = reference.get("clock_anchors")
    windows = []
    for window in reference.get("review_windows", []):
        start, end = window.get("start_video_s"), window.get("end_video_s")
        if (not seconds(start) or not seconds(end) or not 0 <= start < end
                or (anchors and (start < anchors[0]["video_s"] or end > anchors[-1]["video_s"]))
                or rate * start + offset < records[0]["observed_at_s"]
                or rate * end + offset > records[-1]["observed_at_s"]
                or (windows and start <= windows[-1][1])):
            raise ValueError("Review windows must be ordered, disjoint and inside the capture")
        windows.append((start, end))
    if not windows:
        raise ValueError("At least one reviewed interval is required")

    capture_windows = [(rate * start + offset, rate * end + offset) for start, end in windows]

    def window_at(timestamp, intervals):
        return next((i for i, (start, end) in enumerate(intervals) if start <= timestamp <= end), None)

    expected, recorded = defaultdict(list), defaultdict(list)
    seen = set()
    for item in reference.get("operations", []):
        label, action, part, time = (item.get(key) for key in ("id", "action", "object_id", "video_s"))
        window = window_at(time, windows) if seconds(time) else None
        if (not isinstance(label, str) or not label or label in seen
                or not isinstance(action, str) or action not in ACTIONS
                or not isinstance(part, str) or not part or window is None):
            raise ValueError("Every video operation needs a unique ID, mapped part, action and reviewed time")
        seen.add(label)
        expected[(window, action, part)].append((rate * time + offset, label))
    for record in records:
        if record["kind"] != "operation" or record.get("action") not in ACTIONS or not record.get("object_id"):
            continue
        timestamp = record["observed_at_s"]
        window = window_at(timestamp, capture_windows)
        if window is not None:
            recorded[(window, record["action"], record["object_id"])].append((timestamp, record["event_id"]))

    matched, missing, unmatched = [], [], []
    for key in sorted(expected.keys() | recorded.keys()):
        observations = sorted(recorded[key])
        cursor = 0
        for time, label in sorted(expected[key]):
            while cursor < len(observations) and observations[cursor][0] < time - tolerance:
                unmatched.append(observations[cursor][1])
                cursor += 1
            if cursor == len(observations) or observations[cursor][0] > time + tolerance:
                missing.append(label)
                continue
            observed_at, event_id = observations[cursor]
            matched.append({"annotation_id": label, "observation_id": event_id, "delta_s": observed_at - time})
            cursor += 1
        unmatched.extend(event_id for _, event_id in observations[cursor:])

    return {
        "schema": "quest-video-operation-coverage/1", "session_id": records[0]["session_id"],
        "reference_provenance": "reviewer-declared independent video annotation",
        "alignment": {"capture_seconds_per_video_second": rate, "capture_offset_s": offset,
                      "anchor_count": len(anchors) if anchors else 0, "tolerance_s": tolerance},
        "reviewed_operations": len(seen), "matched": matched, "missing_annotation_ids": missing,
        "unmatched_observation_ids": unmatched,
        "coverage": len(matched) / len(seen) if seen else None,
        "declared_gaps": sum(row["kind"] == "gap" for row in records),
    }


def evaluate_files(capture, video, reference_path, *, records=None):
    reference_bytes = reference_path.read_bytes()
    reference = load_json(reference_bytes)
    for field, path in (("capture_sha256", capture), ("video_sha256", video)):
        if reference.get(field) != file_hash(path):
            raise ValueError(f"Frozen reference does not match {field}")
    report = evaluate(read_observations(capture) if records is None else records, reference)
    report.update(capture_sha256=reference["capture_sha256"], video_sha256=reference["video_sha256"],
                  reference_sha256=sha256(reference_bytes).hexdigest())
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("capture", "video", "reference", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    try:
        report = evaluate_files(args.capture, args.video, args.reference)
    except ValueError as error:
        parser.error(str(error))
    with args.output.open("xb") as output:
        output.write(encode(report))


if __name__ == "__main__":
    main()
