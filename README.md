# TRACER video tracking

Restart the FastAPI backend and rebuild or restart the frontend after updating. The backend applies [migration 003](db/migrations/003_object_tracks.sql) on startup by default. Run it manually after migrations 001 and 002 if `RUN_MIGRATIONS_ON_STARTUP=false`. Use API mode (`VITE_USE_MOCK_DATA=false`) to view real tracks.

Open a recording in **Video Library**. For recordings processed before track storage was added, choose **Reprocess video**. This runs a new job against the saved source, including the configured media storage steps. A successful run replaces that video's default event results. Previous events and media remain accessible by session ID. Reprocessing does not merge separate uploads of the same file.

## Counting in queries

- Read `track_counts` on `GET /api/videos/{video_id}` or its `/status` endpoint. A completed recording might return `{"person": 3, "car": 1}`. An empty object means no confirmed tracks. A null value means counts are unavailable.
- `GET /api/videos/{video_id}/tracks` returns each confirmed subject once. Every sample contains video time in seconds followed by left, top, right and bottom in source pixels. **Track boxes** in the full recording player uses these coordinates. Saved media stays unchanged.
- An entry and an exit can refer to one person. Count the distinct pair `(session_id, local_track_id)` for filtered events, or use `global_track_id`. Filter by `primary_class` for the subject. Other labels in `detected_objects` describe context, such as a nearby bag. A confirmed bag has its own track.
- Tracks estimate distinct subjects during a recording. A long absence, camera cut or difficult occlusion can split a track. Similar-looking people can swap IDs. IDs have no identity meaning across recordings or cameras.

For example, this counts subjects involved in entries on one completed processing run, even if a track crosses several lines.

```sql
SELECT t.class_name, count(*) AS subjects
FROM object_tracks t
JOIN processing_jobs j ON j.session_id = t.session_id
WHERE j.job_id = $1 AND j.status = 'completed'
  AND EXISTS (
    SELECT 1 FROM events e
    WHERE e.session_id = t.session_id AND e.local_track_id = t.local_track_id
      AND e.event_type = 'entry'
  )
GROUP BY t.class_name;
```

## Camera tuning

Use [backend/.env.example](backend/.env.example) for the defaults. Existing environment settings override them. The worker targets 8 samples per second during motion and 2 during stationary tracking. YOLO passes scores above 0.10 to ByteTrack for continuity. New tracks require the higher of the YOLO and activation thresholds (both 0.35 by default). Indexing requires at least two strong observations. General activity also requires three strong observations or one second of duration.

Check a few manually counted clips from each camera before changing thresholds. Compare missed subjects, duplicate IDs and wrong classes separately. For distant objects, try a larger `YOLO_IMAGE_SIZE` or a larger local YOLO model, then measure accuracy and processing time. Check `YOLO_ALLOWED_CLASSES` for the classes you want to find. Tune `TRACK_LOST_BUFFER_SEC` cautiously because longer gaps increase the chance of joining different subjects.
