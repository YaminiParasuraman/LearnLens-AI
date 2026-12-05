const VIDEO_TIME = String.raw`\d{1,2}:\d{2}(?::\d{2})?`;
const VIDEO_TIME_RANGE = new RegExp(
  String.raw`\[?\b${VIDEO_TIME}\b\]?(?:\s*[–—-]\s*\[?\b${VIDEO_TIME}\b\]?)?`,
  'g'
);

export function stripNoteTimestampReferences(value) {
  if (typeof value !== 'string') return '';

  return value
    .split(/(`[^`]*`)/g)
    .map((part, index) => {
      if (index % 2 === 1) return part;
      return part
        .replace(/\bearliest relevant timestamp\b/gi, '')
        .replace(/\b(?:primary\s+|source\s+)?timestamp\s*:?\s*/gi, '')
        .replace(/\bcaptured\s+at\s*/gi, '')
        .replace(VIDEO_TIME_RANGE, '')
        .replace(/[ \t]{2,}/g, ' ');
    })
    .join('');
}
