# Tracking evidence and evaluation

The backend startup migration 006 adds evidence tables and optional job and event fields. Existing videos, IDs and trajectory samples stay readable. Reprocess a recording to populate new evidence. Previous runs remain separate. The migration does not infer historical relationships from old item tags.

## Run a benchmark

Run from the backend folder in PowerShell. The first command checks the scorer against identical synthetic input. The next two use the same manual annotation file to compare the detector with the published tracking result.

```powershell
.\.venv\Scripts\python.exe -m app.benchmark tests/fixtures/benchmark.json --predictions tests/fixtures/benchmark.json
.\.venv\Scripts\python.exe -m app.benchmark labels.json --video recording.mp4
.\.venv\Scripts\python.exe -m app.benchmark labels.json --session <completed-session-uuid>
```

Use one annotation file per recording. Copy the structure in [the example](tests/fixtures/benchmark.json).

- `frames` lists zero-based source frame numbers with exhaustive labels. Include empty frames.
- Each box is `[frame, class, identity, left, top, right, bottom]` in original image pixels. Keep the same identity across occlusion and re-entry. Annotate every visible object of each enabled class on each labeled frame.
- Optional `crossings` contains `[seconds, zone, entry_or_exit, class]` for **all** entry and exit events in the recording. A prediction matches once within one second of the same zone, direction and class.
- Offline predictions use the same boxes and crossings. Session evaluation uses exact source frames. A skipped labeled frame has no predictions. Choose frames on the target inference cadence for tracking comparisons. Label intermediate frames separately when measuring sampling losses. Raw video mode runs YOLO on every labeled frame at the configured activation threshold.
- Metrics are fractions. Precision, recall and ID matches use class-aware one-to-one matching at IoU ≥ 0.5. HOTA averages localization thresholds 0.05 through 0.95. A possible merge is a predicted ID matched to multiple annotated subjects. A switch counts a change since the last match for an annotated subject. Undefined denominators return null. Count errors compare distinct identities over labeled frames.
- Keep a held-out set with low light, occlusion, similar clothing, fast crossings, distant subjects, stationary items and handoffs. Record the camera, lighting, model, settings, session ID and results for each clip. The included fixture tests arithmetic only.

## Inspect evidence

- `GET /api/videos/{video_id}/tracks` retains the original samples and best crop. Each segment contributes up to five strong views with source frame, seconds, crop box, quality score and local crop URL. A merged identity can have more than five. Its relationships list gives item IDs and observation intervals. A single nearby person allows proximity evidence. Sustained shared displacement provides a possible carrying cue. Movement together cannot prove ownership, pickup or release.
- `GET /api/videos/{video_id}/tracklets` returns source segments before appearance and edge-return merges. Each sample has a parallel observation `[source_frame, confidence, strong, resume]`. Short gaps within a segment include tracker or geometry resume metadata. A link on a segment describes its proposed predecessor and acceptance. Add `?exclude_link=8` to preview removing the incoming link on segment 8. Repeat the parameter for more exclusions. Preview IDs are recomputed without changing published IDs or events. Short tracker resumes remain inside their segment.
- Job status and video details include `coverage`. A missing tail beyond 0.5% of expected frames or duration, with a one-frame floor and one-second cap, fails the job. Smaller discrepancies can return a warning. Estimates rely on container metadata and decoded timestamps. Media already truncated before upload may have internally consistent metadata.
- Event `clip_start_sec` and `clip_end_sec` describe the first and last source frames in the preview. If `clip_truncated` is true, use `source_video_url` with `timestamp_sec` and `end_timestamp_sec` for the full event. The preview length cap still applies. Keep the original video and the local snapshots volume available.
