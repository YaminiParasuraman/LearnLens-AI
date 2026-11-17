/**
 * Formats a duration in seconds into MM:SS or HH:MM:SS format
 * @param {number} seconds
 * @returns {string} formatted time string
 */
export function formatTimestamp(seconds) {
  if (seconds === null || seconds === undefined || isNaN(seconds)) {
    return '00:00';
  }
  const totalSeconds = Math.floor(seconds);
  const hrs = Math.floor(totalSeconds / 3600);
  const mins = Math.floor((totalSeconds % 3600) / 60);
  const secs = totalSeconds % 60;

  const pad = (num) => String(num).padStart(2, '0');

  if (hrs > 0) {
    return `${pad(hrs)}:${pad(mins)}:${pad(secs)}`;
  }
  return `${pad(mins)}:${pad(secs)}`;
}

/**
 * Parses a MM:SS or HH:MM:SS string or bracketed timestamp into seconds
 * @param {string|number} timeStr
 * @returns {number} seconds
 */
export function parseTimestamp(timeStr) {
  if (typeof timeStr === 'number') return timeStr;
  if (!timeStr || typeof timeStr !== 'string') return 0;
  const cleaned = timeStr.trim().replace(/[\[\]]/g, '');
  const parts = cleaned.split(':').map(Number);
  if (parts.length === 2 && !isNaN(parts[0]) && !isNaN(parts[1])) {
    return (parts[0] * 60) + parts[1];
  } else if (parts.length === 3 && !isNaN(parts[0]) && !isNaN(parts[1]) && !isNaN(parts[2])) {
    return (parts[0] * 3600) + (parts[1] * 60) + parts[2];
  }
  const asFloat = parseFloat(cleaned);
  return isNaN(asFloat) ? 0 : asFloat;
}


