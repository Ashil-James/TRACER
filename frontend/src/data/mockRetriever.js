import { formatTimestampLabel } from '@/lib/utils'

/**
 * Deterministic evidence-grounded mock retrieval engine.
 * Searches ONLY the provided indexed mock events array.
 * NEVER fabricates detections, timestamps, or confidence scores.
 */

const STOP_WORDS = new Set([
  'find',
  'a',
  'an',
  'the',
  'show',
  'me',
  'search',
  'for',
  'look',
  'looking',
  'someone',
  'any',
  'all',
  'in',
  'on',
  'at',
  'of',
  'to',
  'with',
  'near',
  'by',
  'who',
  'is',
  'was',
  'were',
  'are',
  'be',
  'that',
  'this',
  'from',
  'through',
  'past',
  'area',
  'recording',
  'recordings',
  'video',
  'videos',
  'cctv',
  'footage',
  'clip',
  'clips',
  'identify',
  'locate',
  'events',
  'event',
  'during',
  'time',
  'specific',
])

const SYNONYM_MAP = {
  vehicles: ['vehicle', 'car', 'sedan', 'truck', 'van'],
  vehicle: ['vehicle', 'car', 'sedan'],
  car: ['vehicle', 'car', 'sedan'],
  sedan: ['vehicle', 'car', 'sedan'],
  cars: ['vehicle', 'car', 'sedan'],
  bike: ['bicycle', 'rider'],
  bicycle: ['bicycle', 'rider'],
  cycling: ['bicycle', 'rider'],
  cyclist: ['bicycle', 'rider'],
  luggage: ['suitcase'],
  bag: ['bag', 'backpack', 'suitcase'],
  backpack: ['backpack'],
  rucksack: ['backpack'],
  phone: ['phone', 'smartphone'],
  smartphone: ['phone', 'smartphone'],
  loiter: ['loitering', 'pacing'],
  loitering: ['loitering', 'pacing'],
  pacing: ['loitering', 'pacing'],
  waiting: ['loitering', 'reception'],
  matching: ['101', 'track', 'red', 'bag'],
  appearances: ['101', 'track', 'entry', 'exit'],
  multiple: ['101', 'track'],
  cross: ['101', 'track'],
  entering: ['entry', 'inward', 'gate', 'barrier'],
  enter: ['entry', 'inward', 'gate'],
  exiting: ['exit', 'returns'],
  exit: ['exit'],
  bottle: ['bottle', 'water'],
  vest: ['vest', 'yellow', 'delivery'],
  delivery: ['delivery', 'bicycle', 'vest'],
  kurta: ['kurta', 'blue', 'woman'],
  woman: ['woman', 'kurta', 'suitcase'],
  man: ['man', 'jacket', 'dark'],
  jacket: ['jacket', 'dark'],
  hoodie: ['hoodie', 'grey'],
  lobby: ['lobby', 'reception', 'elevator'],
  reception: ['reception', 'lobby'],
  elevator: ['elevator', 'elevators', 'lobby'],
  parking: ['parking', 'barrier', 'sedan', 'vehicle'],
  gate: ['gate', 'turnstile', 'north'],
  courtyard: ['courtyard', 'walkway'],
  shirt: ['shirt', 'red'],
}

export function retrieveMockEvidence(query, events, options = {}) {
  const { cameraScope = 'all', crossCameraMode = false, eventType = 'all' } = options
  const cleanQuery = (query || '').trim().toLowerCase()

  if (!cleanQuery) {
    return {
      text: 'Enter a description of a person, object, vehicle, or event to search indexed pre-recorded videos.',
      evidenceIds: [],
      status: 'empty',
    }
  }

  let pool = [...events]
  if (cameraScope && cameraScope !== 'all') {
    pool = pool.filter((evt) => evt.camera_id === cameraScope)
  }
  if (eventType && eventType !== 'all') {
    pool = pool.filter((evt) => evt.event_type === eventType)
  }

  // Handle cross-camera / matching appearance intent explicitly
  const isCrossMatchIntent =
    crossCameraMode ||
    /matching appearance|same person|track|across.*recording|re-?appear/.test(cleanQuery)

  const rawTokens = cleanQuery
    .replace(/[^a-z0-9\s]/g, ' ')
    .split(/\s+/)
    .filter((t) => t.length > 1 && !STOP_WORDS.has(t))

  // Expand synonyms carefully
  const expandedGroups = rawTokens.map((tok) => {
    const syns = SYNONYM_MAP[tok] || [tok]
    return new Set([tok, ...syns])
  })

  // Check if query asks for time-window browsing generally
  const isGeneralTimeQuery =
    /morning|afternoon|recent|today|yesterday|08:|09:|14:|16:|between|during/.test(cleanQuery) &&
    rawTokens.every((t) => ['morning', 'afternoon', 'recent', 'today', 'yesterday', 'between', 'pm', 'am'].includes(t))

  if (isGeneralTimeQuery) {
    const timeFiltered = pool.filter((evt) => {
      if (cleanQuery.includes('morning')) return evt.video_filename.includes('morning')
      if (cleanQuery.includes('afternoon') || cleanQuery.includes('pm')) return evt.video_filename.includes('pm')
      return true
    })
    const results = timeFiltered.slice(0, 4)
    if (results.length === 0) {
      return {
        text: 'No indexed demo events match the selected time filter and camera scope.',
        evidenceIds: [],
        status: 'no_match',
      }
    }
    return {
      text: `Found ${results.length} indexed demo ${results.length === 1 ? 'event' : 'events'} matching your time-based query across uploaded recordings. Showing source clips and timestamps below (mock dataset).`,
      evidenceIds: results.map((e) => e.event_id),
      status: 'matched',
    }
  }

  // Color + garment guard: e.g., "red shirt" should prefer evt_06, NOT red bag
  const wantsRedShirt = /\bred\b/.test(cleanQuery) && /\bshirt\b/.test(cleanQuery)
  const wantsRedBag = /\bred\b/.test(cleanQuery) && /\bbag\b/.test(cleanQuery)

  const scored = pool
    .map((evt) => {
      const haystack = [
        evt.vlm_caption,
        evt.camera_name,
        evt.camera_id,
        evt.location,
        evt.video_filename,
        evt.video_title,
        evt.event_type.replace('_', ' '),
        evt.zone_name.replace('_', ' '),
        evt.global_track_id,
        ...(evt.detected_objects || []),
      ]
        .join(' ')
        .toLowerCase()

      let score = 0
      let matchedTokens = 0

      for (const group of expandedGroups) {
        let hit = false
        for (const term of group) {
          const regex = new RegExp(`\\b${term}\\b`, 'i')
          if (regex.test(haystack)) {
            hit = true
            score += evt.detected_objects.includes(term) ? 2.5 : 1.5
            break
          }
        }
        if (hit) matchedTokens += 1
      }

      if (wantsRedShirt) {
        if (haystack.includes('red shirt')) score += 6
        else score -= 4
      }
      if (wantsRedBag) {
        if (haystack.includes('red canvas') || haystack.includes('red bag')) score += 6
        else score -= 3
      }
      if (isCrossMatchIntent && evt.local_track_id === 101 && expandedGroups.length <= 2) {
        score += 3
      }

      return { evt, score, matchedTokens }
    })
    .filter((item) => item.score > 1.2 && item.matchedTokens > 0)
    .sort((a, b) => b.score - a.score)

  // Keep only strong relative matches so irrelevant cards aren't mixed in
  const topScore = scored[0]?.score || 0
  const filtered = scored
    .filter((item) => item.score >= Math.max(1.5, topScore * 0.55))
    .slice(0, isCrossMatchIntent ? 6 : 4)
    .map((item) => item.evt)

  if (filtered.length === 0) {
    const scopeNote =
      cameraScope !== 'all'
        ? ` within camera "${cameraScope}". Try switching the scope to "All Indexed Videos"`
        : ' in the currently indexed pre-recorded demo videos'
    return {
      text: `No matching evidence was found for "${query.trim()}"${scopeNote}. T.R.A.C.E.R. only reports grounded results from indexed recordings and does not fabricate timestamps or detections.`,
      evidenceIds: [],
      status: 'no_match',
    }
  }

  // Group count summary grounded strictly in returned events
  const uniqueVideos = new Set(filtered.map((e) => e.video_filename))
  const omittedConfidenceCount = filtered.filter((e) => typeof e.confidence !== 'number').length
  const firstTs = formatTimestampLabel(filtered[0].timestamp_sec)
  const extraNote =
    omittedConfidenceCount > 0
      ? ` Note: ${omittedConfidenceCount} returned ${omittedConfidenceCount === 1 ? 'record omits' : 'records omit'} a backend confidence score, so none is displayed.`
      : ''

  const text =
    filtered.length === 1
      ? `Found 1 matching demo event in ${filtered[0].camera_name} (${filtered[0].video_filename}) at ${firstTs}.${extraNote}`
      : `Found ${filtered.length} matching demo events across ${uniqueVideos.size} uploaded ${uniqueVideos.size === 1 ? 'recording' : 'recordings'}.${extraNote}`

  return {
    text,
    evidenceIds: filtered.map((e) => e.event_id),
    status: 'matched',
  }
}
