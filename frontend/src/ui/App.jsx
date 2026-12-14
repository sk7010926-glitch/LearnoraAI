import React, { useEffect, useRef, useState } from 'react';
import { ApiError, bootstrap, clearSession, currentLaunch, request, upload } from '../client/api.js';
import { formatUploadDate, isoUploadDate } from './date.js';
import StudyWorkspace from '../study/StudyWorkspace.jsx';
import { sourcePoint } from '../study/evidence.js';

const MAX = 5242880;
const message = error => error instanceof Error ? error.message : 'Local service unavailable. Retry.';
const safeName = name => name;
const label = (kind, ordinal) => `${kind === 'pdf' ? 'Page' : 'Paragraph'} ${ordinal}`;
function trapDialog(event) {
  if (event.key !== 'Tab') return;
  const controls = [...event.currentTarget.querySelectorAll('button:not(:disabled),input:not(:disabled)')];
  const first = controls[0], last = controls.at(-1);
  if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); }
  else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); }
}

export default function App() {
  const [ready, setReady] = useState(null), [library, setLibrary] = useState(null), [selected, setSelected] = useState(null);
  const [listError, setListError] = useState(''), [error, setError] = useState(''), [notice, setNotice] = useState('');
  const [announcement, setAnnouncement] = useState('Checking local services.');
  const [importOpen, setImportOpen] = useState(false), [file, setFile] = useState(null), [fileError, setFileError] = useState('');
  const [transfer, setTransfer] = useState(null), [operation, setOperation] = useState(null), [deleting, setDeleting] = useState(false);
  const [activeUnit, setActiveUnit] = useState(0), [view, setView] = useState('summary');
  const [highlight, setHighlight] = useState(null), [sourceReturn, setSourceReturn] = useState(null);
  const generation = useRef(0), transferAbort = useRef(null), lastTrigger = useRef(null), deleteTrigger = useRef(null);
  const blocked = ready?.storage !== 'ready';
  useEffect(() => { if (notice) setAnnouncement(notice); }, [notice]);
  useEffect(() => {
    const unit = selected?.units?.[activeUnit];
    if (unit) setAnnouncement(`${label(selected.document.kind, unit.ordinal)} of ${selected.units.length}.`);
  }, [selected, activeUnit]);

  async function refresh() {
    setListError(''); setLibrary(null);
    try { setLibrary((await request('/documents')).body.documents); }
    catch (e) { setListError(message(e)); if (e.status === 401) reset(); }
  }
  async function check() {
    setError(''); setReady(null); setSelected(null); generation.current++;
    try {
      await bootstrap(); const state = (await request('/readiness')).body; setReady(state);
      setAnnouncement(`${state.storage === 'ready' ? 'Local storage ready.' : 'Local storage unavailable.'} Privacy checks pending. Use synthetic documents only.`);
      if (state.storage === 'ready') await refresh();
    } catch (e) { setError(message(e)); }
  }
  function reset() { generation.current++; setSelected(null); setLibrary(null); clearSession(); setReady(null); setError('Session expired. Check local services to start again.'); }
  useEffect(() => { check(); return () => { generation.current++; transferAbort.current?.abort(); clearSession(); }; }, []);
  async function open(doc) {
    const g = ++generation.current; setSelected(null); setError(''); setActiveUnit(0); setView(ready?.inference === 'ready' ? 'summary' : 'reader'); setHighlight(null); setSourceReturn(null);
    try {
      const result = await request(`/documents/${encodeURIComponent(doc.id)}`);
      if (g !== generation.current || currentLaunch() == null) return;
      if (result.body.document.id !== doc.id || result.etag !== `"${result.body.document.version}"`) throw new ApiError('stale_document', 'Document version changed. Refresh the library.', 412);
      setSelected({ ...result.body, etag: result.etag });
      requestAnimationFrame(() => document.getElementById('reader-heading')?.focus());
    } catch (e) { if (g === generation.current) { setError(message(e)); await refresh(); } }
  }
  function closeReader() { generation.current++; setSelected(null); setActiveUnit(0); setView('summary'); setHighlight(null); setSourceReturn(null); requestAnimationFrame(() => lastTrigger.current?.focus()); }
  function changeView(next) { setView(next); setHighlight(null); setSourceReturn(null); }
  function viewSource(point, tool, index) {
    if (!selected || !sourcePoint(point, selected.document, selected.units, selected.text)) { setNotice('The cited source could not be verified.'); return; }
    const unitIndex = selected.units.findIndex(item => item.ordinal === point.range.ordinal);
    setActiveUnit(unitIndex); setHighlight(point.range); setSourceReturn({ tool, index });
    requestAnimationFrame(() => document.getElementById('cited-passage')?.focus());
  }
  function returnToPoint() { const target = sourceReturn; setSourceReturn(null); setHighlight(null); requestAnimationFrame(() => document.getElementById(`citation-${target.index}`)?.focus()); }
  function tabKeys(event) {
    if (ready?.inference !== 'ready') return;
    const tabs = ['reader', 'summary', 'ask'];
    const at = tabs.indexOf(view);
    const next = event.key === 'Home' ? 0 : event.key === 'End' ? 2 : event.key === 'ArrowRight' ? (at + 1) % 3 : event.key === 'ArrowLeft' ? (at + 2) % 3 : -1;
    if (next >= 0) { event.preventDefault(); changeView(tabs[next]); document.getElementById(`${tabs[next]}-tab`)?.focus(); }
  }
  function moveUnit(next) {
    setActiveUnit(next);
    if (next === 0 || next === units.length - 1) {
      requestAnimationFrame(() => document.getElementById(next === 0 ? 'next-unit' : 'previous-unit')?.focus());
    }
  }
  function closeDelete() { setDeleting(false); requestAnimationFrame(() => deleteTrigger.current?.focus()); }
  function focusLibrary() { requestAnimationFrame(() => document.querySelector('.row button, .toolbar .primary')?.focus()); }
  function choose(candidate) {
    setFile(candidate || null); setFileError('');
    if (!candidate) return;
    if (!/\.(pdf|txt)$/i.test(candidate.name)) setFileError('Choose a PDF or UTF-8 TXT file.');
    else if (!candidate.size) setFileError('Choose a nonempty file.');
    else if (candidate.size > MAX) setFileError('Choose a file no larger than 5 MiB.');
  }
  async function watch(job, kind) {
    const launch = currentLaunch(), startedGeneration = generation.current;
    if (job.launchId !== launch) { setNotice('Operation belongs to an earlier session. Refresh the library.'); await refresh(); return; }
    setOperation(job);
    let announcedStage = `${job.state}:${job.stage}`;
    setAnnouncement(kind === 'delete' ? 'Removing document.' : `Processing document: ${job.stage}.`);
    while (job && !['succeeded', 'failed', 'cancelled'].includes(job.state)) {
      await new Promise(resolve => setTimeout(resolve, 1000));
      if (launch !== currentLaunch()) return;
      try { job = (await request(`/operations/${encodeURIComponent(job.id)}`)).body;
        if (job.launchId !== launch) throw new ApiError('unauthorized', 'Operation session changed. Refresh the library.', 401);
        setOperation(job);
        const stage = `${job.state}:${job.stage}`;
        if (stage !== announcedStage) { announcedStage = stage; setAnnouncement(`${kind === 'delete' ? 'Removal' : 'Import'} ${job.state}: ${job.stage}.`); }
      }
      catch (e) { setNotice(kind === 'delete' ? 'Removal is incomplete. Learnora will check cleanup at startup. Refresh the library after recovery.' : 'Operation status unavailable. Refresh the library before retrying.'); setOperation(null); await refresh(); return; }
    }
    setOperation(null);
    if (job?.state === 'succeeded') {
      await refresh();
      if (kind === 'import' && job.result?.document) { setImportOpen(false); setFile(null); if (generation.current === startedGeneration) await open(job.result.document); setNotice('Document imported.'); }
      if (kind === 'delete') { setNotice('Document removed from Learnora.'); setAnnouncement('Document removed from Learnora.'); focusLibrary(); }
    } else { setNotice(kind === 'delete' ? 'Removal is incomplete. Learnora will check cleanup at startup. Refresh the library after recovery.' : job?.error?.message || 'Import did not complete. Correct the file or retry.'); await refresh(); }
  }
  async function submitImport(event) {
    event.preventDefault(); if (!file || fileError) return;
    const abort = new AbortController(); transferAbort.current = abort; setTransfer({ sent: 0, total: file.size, computable: false }); setError(''); setAnnouncement('Sending document to the local service.');
    try {
      const job = await upload(file, (sent, total, computable) => setTransfer({ sent, total, computable }), abort.signal);
      setTransfer(null); setImportOpen(false); setFile(null); await watch(job, 'import');
    } catch (e) { setTransfer(null); setFileError(message(e)); setAnnouncement('Upload interrupted or rejected. Check the file and refresh the library before retrying.'); await refresh(); }
    finally { transferAbort.current = null; }
  }
  async function cancelOperation() {
    if (!operation?.cancellable) return;
    try { setOperation((await request(`/operations/${encodeURIComponent(operation.id)}/cancel`, { method: 'POST' })).body); }
    catch { setNotice('Cancellation could not be confirmed. Checking operation status.'); }
  }
  async function confirmDelete() {
    const source = selected; if (!source) return;
    setDeleting(false); generation.current++; setSelected(null); setHighlight(null); setSourceReturn(null); setNotice('Removing document and linked data…');
    try {
      const job = (await request(`/documents/${encodeURIComponent(source.document.id)}`, { method: 'DELETE', headers: { 'If-Match': source.etag, 'X-Confirm-Delete': 'yes' } })).body;
      await watch(job, 'delete');
    } catch (e) { setNotice(e.status === 412 ? 'Document version changed. Refresh the library before deletion.' : 'Removal is incomplete or unconfirmed. Learnora will check cleanup at startup.'); await refresh(); }
  }
  const doc = selected?.document;
  const units = selected?.units || [];
  const unit = units[activeUnit];
  return <>
    <a className="skip" href="#main">Skip to content</a>
    <header><div className="shell head"><strong>Learnora AI</strong><span>{ready?.inference === 'ready' ? 'Model available' : ready ? 'Local model unavailable; reading available when storage is ready' : 'Checking local services…'}</span></div></header>
    <main id="main" className="shell">
      <p className="privacy" role="status" tabIndex="0" aria-label="Privacy checks pending. Use synthetic documents only.">Privacy checks pending. Use synthetic documents only.</p>
      <p className="sr-only" role="status" aria-live="polite" aria-atomic="true">{announcement}</p>
      {error && <div className="alert" role="alert">{error} <button onClick={check}>Check again</button></div>}
      {ready?.storage === 'blocked' && <div className="alert" role="alert">Local storage is unavailable. Check storage and restart if necessary. <button onClick={check}>Check again</button></div>}
      {ready?.storage === 'checking' && <p role="status">Checking local storage… <button onClick={check}>Check again</button></p>}
      {notice && <p className="notice">{notice}</p>}
      {operation && <div className="notice"><strong>{operation.kind === 'delete' ? 'Removing document' : 'Processing document'}</strong>: {operation.stage || operation.state}{operation.total ? ` (${operation.completed}/${operation.total})` : ''} {operation.cancellable && <button onClick={cancelOperation}>Cancel processing</button>}</div>}
      {!blocked && (doc ? <>
        <div className="toolbar"><button onClick={closeReader}>Back to Library</button><h1>{safeName(doc.displayName)}</h1><button onClick={event => { deleteTrigger.current = event.currentTarget; setDeleting(true); }}>Delete document</button></div>
        <div className="workspace-tabs" role="tablist" aria-label="Workspace views" onKeyDown={tabKeys}>{['reader', 'summary', 'ask'].map(tab => <button key={tab} id={`${tab}-tab`} role="tab" aria-selected={view === tab} tabIndex={view === tab ? 0 : -1} disabled={ready?.inference !== 'ready' && tab !== 'reader'} onClick={() => changeView(tab)}>{tab === 'ask' ? 'Ask' : tab[0].toUpperCase() + tab.slice(1)}</button>)}</div>
        <div className={`reader-layout ${sourceReturn ? 'source-open' : ''}`}><section className={`card reader-panel ${ready?.inference === 'ready' && view !== 'reader' && !sourceReturn ? 'mobile-hidden' : ''}`} aria-label="Document reader"><h2 id="reader-heading" tabIndex="-1">Reader</h2>{sourceReturn && <button onClick={returnToPoint}>Return to point {sourceReturn.index + 1}</button>}<div className="unit-controls"><button id="previous-unit" disabled={activeUnit === 0} onClick={() => moveUnit(activeUnit - 1)}>Previous</button><span>{unit ? `${label(doc.kind, unit.ordinal)} of ${units.length}` : 'No source units'}</span><button id="next-unit" disabled={activeUnit >= units.length - 1} onClick={() => moveUnit(activeUnit + 1)}>Next</button></div>
          {unit && <article><h3>{label(doc.kind, unit.ordinal)}</h3>{unit.readable ? highlight?.ordinal === unit.ordinal ? <p className="source">{selected.text.slice(codePointToIndex(selected.text, unit.startCp), codePointToIndex(selected.text, highlight.startCp))}<mark id="cited-passage" tabIndex="-1" aria-label={`Cited passage, ${label(doc.kind, unit.ordinal)}`}>{selected.text.slice(codePointToIndex(selected.text, highlight.startCp), codePointToIndex(selected.text, highlight.endCp))}</mark>{selected.text.slice(codePointToIndex(selected.text, highlight.endCp), codePointToIndex(selected.text, unit.endCp))}</p> : <p className="source">{selected.text.slice(codePointToIndex(selected.text, unit.startCp), codePointToIndex(selected.text, unit.endCp))}</p> : <p className="notice">This page has no readable text and is excluded from analysis.</p>}</article>}</section>
          {ready?.inference === 'ready' ? <StudyWorkspace key={`${doc.id}:${doc.version}`} selected={selected} active={view} onSource={viewSource} onReader={() => changeView('reader')} onAnnouncement={setAnnouncement} /> : <aside className="card study-panel" aria-label="Study tools"><h2>Study unavailable</h2><p>The local model is unavailable. Reading remains available.</p></aside>}</div>
      </> : <section aria-label="Document library"><div className="toolbar"><div><h1>Library</h1><p>Open a document to read its sources.</p></div><button className="primary" onClick={event => { lastTrigger.current = event.currentTarget; setImportOpen(true); setFileError(''); }}>Import document</button></div>
        {listError ? <div className="alert" role="alert">{listError} <button onClick={refresh}>Retry</button></div> : library === null ? <p role="status">Loading documents…</p> : library.length === 0 ? <div className="card"><h2>Your library is empty</h2><p>Import a text-based PDF or UTF-8 TXT to begin.</p></div> : <div className="card list">{library.map((item, index) => <div className="row" key={item.id}><button onClick={event => { lastTrigger.current = event.currentTarget; open(item); }} aria-label={`Open ${item.displayName}, ${item.kind.toUpperCase()}, entry ${index + 1}`}>{safeName(item.displayName)}</button><span>{item.kind.toUpperCase()}</span><time dateTime={isoUploadDate(item.createdUtc)}>{formatUploadDate(item.createdUtc)}</time></div>)}</div>}</section>)}
    </main>
    {importOpen && <div className="overlay"><div role="dialog" aria-modal="true" aria-labelledby="import-title" className="dialog" onKeyDown={e => { trapDialog(e); if (e.key === 'Escape' && !transfer) { setImportOpen(false); setFile(null); lastTrigger.current?.focus(); } }}><h2 id="import-title">Import document</h2><p>One text-based PDF or UTF-8 TXT. No scanned-only PDFs. Up to 5 MiB and 30,000 extracted characters.</p><p>Server cancellation begins only after upload acceptance and only while processing is cancellable.</p><form onSubmit={submitImport}><label htmlFor="file">Choose file</label><input id="file" autoFocus type="file" accept=".pdf,.txt,application/pdf,text/plain" aria-describedby={fileError ? 'file-error' : undefined} onChange={e => choose(e.target.files?.[0])} disabled={!!transfer}/>{file && <p>{file.name} ({file.size} bytes)</p>}{fileError && <p id="file-error" className="field-error" role="alert">{fileError}</p>}{transfer && <p>Sending {transfer.sent} bytes{transfer.computable ? ` of ${transfer.total}` : ''}. Closing the transfer may not stop server processing.</p>}<div className="actions"><button type="button" onClick={() => { if (transfer) transferAbort.current?.abort(); else { setImportOpen(false); setFile(null); lastTrigger.current?.focus(); } }}>{transfer ? 'Stop transfer' : 'Cancel'}</button><button className="primary" disabled={!file || !!fileError || !!transfer}>Import</button></div></form></div></div>}
    {deleting && doc && <div className="overlay"><div role="alertdialog" aria-modal="true" aria-labelledby="delete-title" className="dialog" onKeyDown={e => { trapDialog(e); if (e.key === 'Escape') closeDelete(); }}><h2 id="delete-title">Delete “{doc.displayName}”?</h2><p>This removes the local document, extracted text and linked study data. Active work will stop. Your original file stays. You cannot undo this action.</p><div className="actions"><button autoFocus onClick={closeDelete}>Cancel</button><button className="danger" onClick={confirmDelete}>Delete from Learnora</button></div></div></div>}
  </>;
}

export function codePointToIndex(text, offset) { return Array.from(text).slice(0, offset).join('').length; }
