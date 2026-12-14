function uploadDate(unixSeconds) {
  if (!Number.isSafeInteger(unixSeconds) || unixSeconds < 0) return null;
  const date = new Date(unixSeconds * 1000);
  return Number.isNaN(date.getTime()) ? null : date;
}

export const formatUploadDate = unixSeconds => uploadDate(unixSeconds)?.toLocaleString() || 'Date unavailable';
export const isoUploadDate = unixSeconds => uploadDate(unixSeconds)?.toISOString();
