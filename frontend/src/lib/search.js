const ignored = new Set(
  'a an the at on in from of near to with and did does do any there are were was is who what when where how many me show find search for footage video videos see all please'.split(
    ' ',
  ),
)
const equivalent = {
  people: 'person',
  persons: 'person',
  someone: 'person',
  cars: 'car',
  vehicles: 'vehicle',
  enter: 'entry',
  entered: 'entry',
  entering: 'entry',
  left: 'exit',
  exiting: 'exit',
  exited: 'exit',
  bikes: 'bicycle',
  bike: 'bicycle',
  bags: 'bag',
}
function words(text) {
  return (text.toLowerCase().match(/[\p{L}\p{N}]+/gu) || []).map((w) =>
    Object.hasOwn(equivalent, w) ? equivalent[w] : w,
  )
}
export function matchEvents(query, events, videos, camera) {
  const ready = new Set(
    videos.filter((v) => v.status === 'Completed' && !v.is_mock).map((v) => v.video_id),
  )
  const terms = words(query).filter((w) => !ignored.has(w))
  if (!terms.length) return []
  return events.filter((e) => {
    if (e.is_mock || !ready.has(e.video_id) || (camera !== 'all' && camera !== e.camera_id))
      return false
    const tokens = new Set(
      words(
        [
          e.primary_class,
          e.event_type,
          e.vlm_caption,
          e.camera_name,
          e.location,
          e.zone_name,
          e.video_title,
          ...(e.detected_objects || []),
        ].join(' '),
      ),
    )
    if (['truck', 'bus', 'car', 'motorcycle'].some((w) => tokens.has(w))) tokens.add('vehicle')
    if (tokens.has('backpack') || tokens.has('handbag')) tokens.add('bag')
    return terms.every((w) => tokens.has(w))
  })
}
