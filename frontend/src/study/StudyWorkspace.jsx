import React, { useEffect, useRef, useState } from 'react';
import { currentLaunch, request } from '../client/api.js';
import { coverageLabel, rangeLabel, sourcePoint } from './evidence.js';

const reasons = {
  missing_evidence: "I couldn't establish this from the passages reviewed.",
  ambiguous: 'The reviewed passages are ambiguous. Try a more specific question.',
  conflicting: "The reviewed passages disagree. I can't give a definitive answer.",
  insufficient_coverage: 'Too little source text was reviewed to establish this.',
};
const finished = state => ['succeeded', 'failed', 'cancelled'].includes(state);

export default function StudyWorkspace({ selected, active, onSource, onReader, onAnnouncement }) {
  const [question, setQuestion] = useState('');
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [fieldError, setFieldError] = useState('');
  const [job, setJob] = useState(null);
  const [slow, setSlow] = useState(false);
  const sequence = useRef(0);
  const activeJob = useRef(null);
  const field = useRef(null);
  const { document: doc, units, text, etag } = selected;

  useEffect(() => {
    sequence.current++;
    setResult(null); setError(''); setFieldError('');
    const old = activeJob.current;
    if (old?.cancellable) request(`/operations/${encodeURIComponent(old.id)}/cancel`, { method: 'POST' }).catch(() => {});
    activeJob.current = null; setJob(null); setSlow(false);
    return () => { sequence.current++; const pending = activeJob.current; if (pending?.cancellable) request(`/operations/${encodeURIComponent(pending.id)}/cancel`, { method: 'POST' }).catch(() => {}); };
  }, [active, doc.id, doc.version]);

  async function run(kind) {
    if (job) return;
    const entered = question.trim();
    if (kind === 'question' && !entered) { setFieldError('Enter a question about this document.'); field.current?.focus(); return; }
    const current = ++sequence.current;
    const launch = currentLaunch();
    setResult(null); setError(''); setFieldError(''); setSlow(false);
    try {
      const response = await request(`/documents/${encodeURIComponent(doc.id)}/${kind === 'summary' ? 'summaries' : 'questions'}`, {
        method: 'POST', headers: { 'If-Match': etag, ...(kind === 'question' ? { 'Content-Type': 'application/json' } : {}) },
        ...(kind === 'question' ? { body: JSON.stringify({ question: entered }) } : {}),
      });
      let next = response.body;
      if (current !== sequence.current || launch !== currentLaunch()) { if (next?.cancellable) request(`/operations/${encodeURIComponent(next.id)}/cancel`, { method: 'POST' }).catch(() => {}); return; }
      if (next.launchId !== launch || next.documentId !== doc.id || next.version !== doc.version) throw Error('Study session changed. Refresh the document.');
      activeJob.current = next; setJob(next);
      onAnnouncement(kind === 'summary' ? 'Selecting summary extracts.' : 'Checking document evidence.');
      const start = Date.now();
      while (!finished(next.state)) {
        await new Promise(resolve => setTimeout(resolve, 1000));
        if (current !== sequence.current || launch !== currentLaunch()) return;
        next = (await request(`/operations/${encodeURIComponent(next.id)}`)).body;
        if (next.launchId !== launch || next.documentId !== doc.id || next.version !== doc.version) throw Error('Study session changed. Refresh the document.');
        activeJob.current = next; setJob(next);
        if (Date.now() - start >= 10000) setSlow(true);
      }
      if (current !== sequence.current) return;
      activeJob.current = null; setJob(null); setSlow(false);
      if (next.state === 'cancelled') { onAnnouncement('Study request cancelled.'); return; }
      if (next.state === 'failed') throw Error(next.error?.message || 'Study request failed. Retry when ready.');
      const data = next.result;
      if (!data || data.aiWarning !== true || !['supported', 'uncertain'].includes(data.outcome)) throw Error('The study result could not be verified.');
      const points = (data.points || []).map(point => sourcePoint(point, doc, units, text)).filter(Boolean);
      if (data.outcome === 'supported' && !points.length) throw Error('The cited source could not be verified. No result was shown.');
      setResult({ ...data, points, task: kind === 'question' ? entered : 'Summary' });
      onAnnouncement(data.outcome === 'uncertain' ? 'The answer is uncertain. Review coverage.' : `${points.length} cited extract${points.length === 1 ? '' : 's'} ready.`);
    } catch (failure) {
      if (current !== sequence.current) return;
      activeJob.current = null; setJob(null); setSlow(false);
      setError(failure.message || 'Study request failed. Retry when ready.');
      onAnnouncement('Study request failed.');
    }
  }

  async function cancel() {
    if (!job?.cancellable) return;
    try { const next = (await request(`/operations/${encodeURIComponent(job.id)}/cancel`, { method: 'POST' })).body; activeJob.current = next; setJob(next); }
    catch { setError('Cancellation could not be confirmed. Checking operation status.'); }
  }

  const coverage = result?.coverage;
  const coverageText = coverageLabel(coverage, units);
  return <aside className={`card study-panel ${active === 'reader' ? 'mobile-hidden' : ''}`} aria-label="Study tools">
    {active === 'summary' ? <section aria-label="Summary"><h2>Key points</h2><p>The local model selects original wording. Check every source.</p><button className="primary" disabled={!!job || !selected} onClick={() => run('summary')}>Generate summary</button></section> : active === 'ask' ? <section aria-label="Ask this document"><h2>Ask this document</h2><label htmlFor="study-question">Question</label><textarea ref={field} id="study-question" value={question} rows="3" disabled={!!job} aria-describedby={fieldError ? 'study-field-error' : undefined} onChange={event => { setQuestion(event.target.value); setFieldError(''); setResult(null); }} onKeyDown={event => { if (event.ctrlKey && event.key === 'Enter' && !job) { event.preventDefault(); run('question'); } }} /><p className="hint">Enter adds a line. Ctrl+Enter asks.</p>{fieldError && <p id="study-field-error" className="field-error" role="alert">{fieldError}</p>}<button className="primary" disabled={!!job} onClick={() => run('question')}>Ask document</button></section> : null}
    {active !== 'reader' && <p className="notice">AI-selected evidence may be inaccurate. Check each cited source. Privacy checks are pending; use synthetic documents only.</p>}
    {job && <div className="study-progress" role="status"><strong>{slow ? 'Still working: ' : 'Processing: '}</strong>{job.stage || job.state}{job.total ? ` (${job.completed}/${job.total})` : ''}{job.cancellable && <button onClick={cancel}>Cancel processing</button>}</div>}
    {error && <p className="alert" role="alert">{error}</p>}
    {result && active !== 'reader' && <div className="study-result"><h3>{result.outcome === 'uncertain' ? 'Uncertain result' : active === 'summary' ? 'Source extracts' : 'Evidence from this document'}</h3>{active === 'ask' && <p><strong>Question:</strong> {result.task}</p>}<p><strong>{coverageText}</strong></p><details><summary>Coverage details</summary><p>Reviewed:</p><ul>{coverage?.reviewed?.map((range, i) => <li key={`r${i}`}>{rangeLabel(range, units, doc.kind)}</li>)}</ul><p>Omitted:</p><ul>{coverage?.omitted?.map((range, i) => <li key={`o${i}`}>{rangeLabel(range, units, doc.kind)}</li>)}</ul>{coverage?.unreadable?.length > 0 && <p>Unreadable: {coverage.unreadable.map(number => `${doc.kind === 'pdf' ? 'page' : 'paragraph'} ${number}`).join(', ')}</p>}</details>{result.outcome === 'uncertain' ? <><p>{reasons[result.reason] || reasons.missing_evidence}</p><button onClick={onReader}>Return to reader</button></> : <ol className="extracts">{result.points.map((point, i) => <li key={`${i}-${point.range.startCp}`}><blockquote>{point.excerpt}</blockquote><button id={`citation-${i}`} aria-label={`View ${doc.kind === 'pdf' ? 'page' : 'paragraph'} ${point.range.ordinal}, result ${i + 1}`} onClick={() => onSource(point, active, i)}>View {doc.kind === 'pdf' ? 'page' : 'paragraph'} {point.range.ordinal}</button></li>)}</ol>}</div>}
  </aside>;
}
