-- ============================================================
-- TRACER Development Seed Data
-- ============================================================

-- 1. Seed Cameras
INSERT INTO cameras (camera_id, name, location, rtsp_url, zones_config, is_active)
VALUES
    (
        'cam_main_gate',
        'Main Gate Entrance',
        'Building A - North Gate',
        'rtsp://192.168.1.101:554/stream1',
        '{"zones": [{"name": "entry_line", "type": "line", "points": [[120, 400], [880, 400]]}]}'::jsonb,
        TRUE
    ),
    (
        'cam_lobby_01',
        'Central Lobby',
        'Building A - Ground Floor',
        'rtsp://192.168.1.102:554/stream1',
        '{"zones": [{"name": "reception_wait", "type": "polygon", "points": [[100, 200], [600, 200], [600, 550], [100, 550]]}]}'::jsonb,
        TRUE
    ),
    (
        'cam_server_room',
        'Server Room Corridor',
        'Building B - Basement',
        'rtsp://192.168.1.103:554/stream1',
        '{"zones": [{"name": "restricted_door", "type": "polygon", "points": [[300, 150], [720, 150], [720, 600], [300, 600]]}]}'::jsonb,
        TRUE
    )
ON CONFLICT (camera_id) DO NOTHING;

-- 2. Seed Tracking Sessions (fixed UUIDs for repeatable local dev)
INSERT INTO tracking_sessions (session_id, camera_id, started_at, ended_at)
VALUES
    ('11111111-1111-1111-1111-111111111111', 'cam_main_gate',   NOW() - INTERVAL '3 hours', NULL),
    ('22222222-2222-2222-2222-222222222222', 'cam_lobby_01',    NOW() - INTERVAL '3 hours', NULL),
    ('33333333-3333-3333-3333-333333333333', 'cam_server_room', NOW() - INTERVAL '3 hours', NULL)
ON CONFLICT (session_id) DO NOTHING;

-- 3. Seed Events (covers all 5 event types + deterministic dummy vectors)
INSERT INTO events (
    camera_id,
    session_id,
    local_track_id,
    event_type,
    zone_name,
    start_timestamp,
    end_timestamp,
    detected_objects,
    confidence,
    vlm_caption,
    snapshot_path,
    clip_path,
    visual_embedding,
    caption_embedding
)
VALUES
    (
        'cam_main_gate',
        '11111111-1111-1111-1111-111111111111',
        101,
        'entry',
        'entry_line',
        NOW() - INTERVAL '2 hours 40 minutes',
        NOW() - INTERVAL '2 hours 39 minutes 52 seconds',
        ARRAY['person', 'bag', 'bottle'],
        0.94,
        'A man wearing a dark jacket carrying a red canvas bag over his shoulder and holding a plastic water bottle enters through the main gate.',
        'storage/snapshots/evt_01.jpg',
        'storage/clips/evt_01.mp4',
        (SELECT array_agg(sin(i * 0.11)::real)::vector(512) FROM generate_series(1, 512) AS i),
        (SELECT array_agg(cos(i * 0.11)::real)::vector(384) FROM generate_series(1, 384) AS i)
    ),
    (
        'cam_lobby_01',
        '22222222-2222-2222-2222-222222222222',
        204,
        'loitering',
        'reception_wait',
        NOW() - INTERVAL '2 hours 15 minutes',
        NOW() - INTERVAL '2 hours 10 minutes',
        ARRAY['person', 'backpack'],
        0.89,
        'A person in a grey hoodie with a black backpack pacing near the reception desk for several minutes while looking at a phone.',
        'storage/snapshots/evt_02.jpg',
        'storage/clips/evt_02.mp4',
        (SELECT array_agg(sin(i * 0.23)::real)::vector(512) FROM generate_series(1, 512) AS i),
        (SELECT array_agg(cos(i * 0.23)::real)::vector(384) FROM generate_series(1, 384) AS i)
    ),
    (
        'cam_server_room',
        '33333333-3333-3333-3333-333333333333',
        307,
        'restricted_access',
        'restricted_door',
        NOW() - INTERVAL '1 hour 45 minutes',
        NOW() - INTERVAL '1 hour 44 minutes 40 seconds',
        ARRAY['person', 'laptop'],
        0.96,
        'An individual wearing a white shirt and dark trousers attempting to badge into the restricted server room door while carrying an open laptop.',
        'storage/snapshots/evt_03.jpg',
        'storage/clips/evt_03.mp4',
        (SELECT array_agg(sin(i * 0.37)::real)::vector(512) FROM generate_series(1, 512) AS i),
        (SELECT array_agg(cos(i * 0.37)::real)::vector(384) FROM generate_series(1, 384) AS i)
    ),
    (
        'cam_main_gate',
        '11111111-1111-1111-1111-111111111111',
        118,
        'general_activity',
        'entry_line',
        NOW() - INTERVAL '1 hour 10 minutes',
        NOW() - INTERVAL '1 hour 9 minutes 50 seconds',
        ARRAY['person', 'bicycle'],
        0.91,
        'A delivery rider in a bright yellow vest wheeling a bicycle past the north gate security booth.',
        'storage/snapshots/evt_04.jpg',
        'storage/clips/evt_04.mp4',
        (SELECT array_agg(sin(i * 0.53)::real)::vector(512) FROM generate_series(1, 512) AS i),
        (SELECT array_agg(cos(i * 0.53)::real)::vector(384) FROM generate_series(1, 384) AS i)
    ),
    (
        'cam_lobby_01',
        '22222222-2222-2222-2222-222222222222',
        219,
        'general_activity',
        'reception_wait',
        NOW() - INTERVAL '45 minutes',
        NOW() - INTERVAL '44 minutes 30 seconds',
        ARRAY['person', 'suitcase'],
        0.93,
        'A woman in a blue kurta pulling a silver rolling suitcase across the central lobby toward the elevators.',
        'storage/snapshots/evt_05.jpg',
        'storage/clips/evt_05.mp4',
        (SELECT array_agg(sin(i * 0.71)::real)::vector(512) FROM generate_series(1, 512) AS i),
        (SELECT array_agg(cos(i * 0.71)::real)::vector(384) FROM generate_series(1, 384) AS i)
    ),
    (
        'cam_main_gate',
        '11111111-1111-1111-1111-111111111111',
        101,
        'exit',
        'entry_line',
        NOW() - INTERVAL '20 minutes',
        NOW() - INTERVAL '19 minutes 54 seconds',
        ARRAY['person', 'bag'],
        0.95,
        'The man wearing a dark jacket and carrying a red canvas bag exits the building through the main gate.',
        'storage/snapshots/evt_06.jpg',
        'storage/clips/evt_06.mp4',
        (SELECT array_agg(sin(i * 0.89)::real)::vector(512) FROM generate_series(1, 512) AS i),
        (SELECT array_agg(cos(i * 0.89)::real)::vector(384) FROM generate_series(1, 384) AS i)
    );