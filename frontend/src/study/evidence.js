export function sourcePoint(point, document, units, text) {
  if (!point || point.documentId !== document.id || point.version !== document.version) return null;
  const range = point.range;
  const unit = units.find(item => item.ordinal === range?.ordinal);
  if (!unit?.readable || !Number.isSafeInteger(range.startCp) || !Number.isSafeInteger(range.endCp) ||
      range.startCp < unit.startCp || range.endCp > unit.endCp || range.startCp >= range.endCp) return null;
  const chars = Array.from(text);
  return chars.slice(range.startCp, range.endCp).join('') === point.excerpt ? { ...point, unit } : null;
}

export function coverageLabel(coverage, units) {
  if (!coverage || !Array.isArray(coverage.reviewed) || !Array.isArray(coverage.omitted) || !Array.isArray(coverage.unreadable)) return 'Coverage unavailable';
  const readable = units.filter(unit => unit.readable);
  const complete = !coverage.partial && !coverage.omitted.length && !coverage.unreadable.length && units.every(unit => unit.readable) && readable.every(unit =>
    coverage.reviewed.some(range => range.ordinal === unit.ordinal && range.startCp === unit.startCp && range.endCp === unit.endCp));
  return complete ? 'All readable text reviewed' : 'Partial coverage';
}

export function rangeLabel(range, units, kind) {
  const unit = units.find(item => item.ordinal === range.ordinal);
  const name = `${kind === 'pdf' ? 'Page' : 'Paragraph'} ${range.ordinal}`;
  return unit ? `${name}, characters ${range.startCp - unit.startCp + 1}–${range.endCp - unit.startCp}` : name;
}
