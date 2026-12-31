"""Compare decoded source coverage with container estimates, in video time."""


def coverage_report(expected, duration, decoded, last_sec, fps):
    processed = last_sec + 1 / fps if decoded else 0
    # Allow a small container rounding discrepancy, never a long missing tail.
    tolerance = min(1., max(1 / fps, duration * .005))
    short = (expected - decoded > min(fps, max(1, expected * .005))
             or duration - processed > tolerance + 1e-6)
    ratios = [1.]
    if expected:
        ratios.append(decoded / expected)
    if duration:
        ratios.append(processed / duration)
    return dict(expected_frames=expected, decoded_frames=decoded,
                expected_duration_sec=duration, processed_duration_sec=round(processed, 4),
                coverage_percent=round(100 * min(ratios), 3) if expected or duration else None,
                status="incomplete" if short or not decoded else
                       "unverified" if not expected and not duration else
                       "warning" if decoded != expected or min(ratios) < .999 else "complete")


def clip_coverage(event):
    if not event.clip_frames:
        return None, None, True
    first, last = event.clip_frames[0], event.clip_frames[-1]
    truncated = (first.timestamp_sec > event.start_timestamp_sec + 1e-6
                 or last.timestamp_sec < event.end_timestamp_sec - 1e-6
                 or last.frame_idx - first.frame_idx + 1 != len(event.clip_frames))
    return first.timestamp_sec, last.timestamp_sec, truncated
