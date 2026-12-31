const ignored = new Set(
  'a an the at on in from of near to with and did does do any there are were was is who what when where how many me show find search for footage video videos see all please this that can you could tell about happened happen happening seen detected appear appeared appears visible recorded count total number times time during throughout give list summarize summary activity events event objects spotted'.split(
    ' ',
  ),
)
const equivalent = {
  people: 'person',
  persons: 'person',
  someone: 'person',
  anyone: 'person',
  humans: 'person',
  cars: 'car',
  vehicles: 'vehicle',
  enter: 'entry',
  entered: 'entry',
  entering: 'entry',
  entries: 'entry',
  left: 'exit',
  leaving: 'exit',
  leave: 'exit',
  exiting: 'exit',
  exited: 'exit',
  exits: 'exit',
  bikes: 'bike',
  motorbike: 'motorcycle',
  motorbikes: 'motorcycle',
  bags: 'bag',
  loiter: 'loitering',
  loitered: 'loitering',
  trucks: 'truck',
  buses: 'bus',
  bicycles: 'bicycle',
  motorcycles: 'motorcycle',
  backpacks: 'backpack',
}
function words(text) {
  return (text.toLowerCase().match(/[\p{L}\p{N}]+/gu) || []).map((w) =>
    Object.hasOwn(equivalent, w) ? equivalent[w] : w,
  )
}
const termsFor = (query) => words(query).filter((w) => !ignored.has(w))
const overview = (query) =>
  !termsFor(query).length &&
  /\b(what|summarize|summary|activity|events|objects|happened)\b/i.test(query)
function matches(terms, text) {
  const tokens = new Set(words(text))
  if (['truck', 'bus', 'car', 'motorcycle'].some((w) => tokens.has(w))) tokens.add('vehicle')
  if (tokens.has('motorcycle') || tokens.has('bicycle')) tokens.add('bike')
  if (tokens.has('backpack') || tokens.has('handbag')) tokens.add('bag')
  return terms.every((w) => tokens.has(w))
}
export function matchEvents(query, events, videos, camera = 'all', videoId = null) {
  const ready = new Map(
    videos
      .filter((v) => v.status === 'Completed' && !v.is_mock && (!videoId || v.video_id === videoId))
      .map((v) => [v.video_id, v]),
  )
  const terms = termsFor(query)
  if (!terms.length && !overview(query)) return []
  return events.filter((e) => {
    const source = ready.get(e.video_id)
    if (!source || e.is_mock || (camera !== 'all' && camera !== e.camera_id)) return false
    if (source.session_id && e.session_id && source.session_id !== e.session_id) return false
    return matches(
      terms,
      [
        e.primary_class,
        e.event_type,
        e.vlm_caption,
        e.camera_name,
        e.location,
        e.zone_name,
        ...(e.detected_objects || []),
      ].join(' '),
    )
  })
}

export function canSearchTracks(query, video) {
  if (!video?.track_counts || overview(query)) return false
  const terms = termsFor(query)
  return terms.length > 0 && !terms.some((t) =>
    ['entry', 'exit', 'loitering', 'restricted', 'access', 'after', 'before', 'between'].includes(t))
}

export function trackMatches(query, video, tracks) {
  const terms = termsFor(query)
  const classOnly = tracks.some((t) => matches(terms, t.class_name)) ||
    ['bag', 'backpack', 'handbag', 'suitcase', 'laptop', 'bottle', 'cell phone']
      .some((name) => matches(terms, name))
  return tracks.flatMap((t) => {
    const description = [t.class_name, t.vlm_caption].join(' ')
    const baseMatch = matches(terms, classOnly ? t.class_name : description)
    const intervals = t.relationships || []
    const interval = !classOnly && !baseMatch && intervals.find((r) =>
      r.relation === 'moving_together' && matches(terms, description + ' carrying ' + r.item_class))
    // Older sessions have only a track-wide item summary.
    const legacy = !classOnly && !intervals.length && t.carried_items?.length &&
      matches(terms, description + ' carrying ' + t.carried_items.join(' '))
    if (!baseMatch && !interval && !legacy) return []
    const view = interval && t.keyframes?.find((v) =>
      v.seconds >= interval.start_sec && v.seconds <= interval.end_sec)
    return [{
      event_id: 'track-' + t.local_track_id,
      video_id: video.video_id,
      primary_class: t.class_name,
      video_title: video.title,
      camera_name: video.camera_name,
      timestamp_sec: interval ? interval.start_sec : t.first_seen_sec,
      thumbnail_url: interval ? view?.crop_url : t.best_crop_url,
      event_type: interval ? 'moving_together' : 'first_seen',
      session_id: video.session_id,
    }]
  })
}

export function answerFor(hits, tracked = false) {
  if (!hits.length)
    return {
      content:
        'I couldn’t find a matching detection. Try a person, object or activity such as “entry”.',
      results: [],
    }
  const sorted = hits.slice().sort((a, b) => a.timestamp_sec - b.timestamp_sec)
  let content
  if (tracked) {
    const counts = new Map()
    for (const hit of sorted)
      counts.set(hit.primary_class, (counts.get(hit.primary_class) || 0) + 1)
    const labels = Array.from(counts, ([name, n]) =>
      name === 'person' ? n + (n === 1 ? ' person' : ' people') : name + ' × ' + n,
    )
    content =
      'Detected ' +
      labels.join(', ') +
      (sorted.some((hit) => hit.event_type === 'moving_together')
        ? '. Matching movement suggests possible carrying. Check the footage to confirm.'
        : '. Each timestamp shows a first appearance. The same subject can be counted again if tracking was interrupted.')
  } else {
    const count = hits.length
    content = 'Found ' + count + (count === 1 ? ' matching event.' : ' matching events.')
    if (count === 1) {
      const hit = hits[0]
      const action = {
        entry: 'entered',
        exit: 'left',
        general_activity: 'was detected',
        loitering: 'was seen lingering',
        restricted_access: 'entered a restricted area',
      }[hit.event_type]
      if (action && hit.primary_class === 'person') {
        const zone = hit.zone_name?.replaceAll('_', ' ')
        content = 'A person ' + action + (zone && zone !== 'general' ? ' near ' + zone : '') + '.'
      }
    }
    const people = hits.filter((e) => e.primary_class === 'person' && e.local_track_id != null)
    if (count > 1 && people.length === count) {
      const n = new Set(people.map((e) => [e.video_id, e.session_id, e.local_track_id].join(':')))
        .size
      content +=
        ' ' + n + (n === 1 ? ' person was' : ' people were') + ' tracked across these events.'
    }
  }
  if (hits.length > 12) content += ' Showing the first 12.'
  return {
    content,
    results: sorted
      .slice(0, 12)
      .map(
        ({
          event_id,
          video_id,
          timestamp_sec,
          camera_name,
          video_title,
          event_type,
          primary_class,
          zone_name,
          thumbnail_url,
          session_id,
        }) => ({
          event_id,
          video_id,
          timestamp_sec,
          camera_name,
          video_title,
          event_type,
          primary_class,
          zone_name,
          thumbnail_url,
          session_id,
        }),
      ),
  }
}
