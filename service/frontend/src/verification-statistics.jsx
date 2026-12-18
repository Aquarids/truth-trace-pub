import React, { useState } from 'react';

const STAGES = {
  intent: '#7c5cc4',
  verifiability: '#537bd6',
  claim_parsing: '#286fbd',
  search_planning: '#1395bd',
  retrieval: '#287f83',
  evidence_analysis: '#2d9365',
  graph_update: '#b17a10',
  aggregation: '#be5c47',
  unclassified: '#77838e',
};

function duration(ms, format) {
  return ms >= 1000 ? `${format(ms / 1000)} s` : `${format(ms)} ms`;
}

function pieBackground(rows, field, total) {
  if (!total) return '#dfeaf1';
  let offset = 0;
  const segments = rows.filter(row => row[field] > 0).map(row => {
    const start = offset;
    offset += row[field] / total * 100;
    return `${row.color} ${start}% ${offset}%`;
  });
  return `conic-gradient(${segments.join(', ')})`;
}

function Pie({ rows, field, total, title, value, empty }) {
  return (
    <figure className="stats-chart">
      <figcaption>{title}</figcaption>
      {total > 0 ? (
        <div className="stats-pie" style={{ background: pieBackground(rows, field, total) }}>
          <span>{value}</span>
        </div>
      ) : <p className="stats-empty-chart">{empty}</p>}
    </figure>
  );
}

export default function VerificationStatistics({ jobs, intentStatistics, language, t }) {
  const [scope, setScope] = useState('all');
  const measuredJobs = jobs.filter(job => job.statistics || job.tokens > 0);
  const selectedJob = measuredJobs.find(job => job.id === scope);
  const chosenJobs = selectedJob ? [selectedJob] : measuredJobs;
  const inputs = chosenJobs.map(job => job.statistics).filter(Boolean);
  if (!selectedJob && intentStatistics) inputs.unshift(intentStatistics);

  const format = new Intl.NumberFormat(language, { maximumFractionDigits: 1 }).format;
  const elapsed = Math.max(0, ...chosenJobs.map(job => job.statistics?.elapsed_ms ?? 0));
  const unclassified = chosenJobs.reduce((total, job) => {
    if (job.status !== 'done') return total;
    const reported = Object.values(job.statistics?.stages ?? {}).reduce((sum, stage) => sum + stage.total_tokens, 0);
    return total + Math.max(0, (job.tokens ?? 0) - reported);
  }, 0);
  const rows = Object.entries(STAGES).map(([name, color]) => {
    const samples = inputs.map(snapshot => snapshot.stages[name]).filter(Boolean);
    const sum = field => samples.reduce((total, sample) => total + sample[field], 0);
    const tokens = name === 'unclassified' ? unclassified : sum('total_tokens');
    return { name, color, duration: sum('duration_ms'), tokens };
  }).filter(row => row.duration > 0 || row.tokens > 0);
  const totalDuration = rows.reduce((sum, row) => sum + row.duration, 0);
  const totalTokens = rows.reduce((sum, row) => sum + row.tokens, 0);
  const percent = (value, total) => total ? `${format(value / total * 100)}%` : '—';

  return (
    <div className="stats-panel">
      <div className="report-heading stats-heading">
        <span>{t('stats.title')}</span>
        {measuredJobs.length > 1 && (
          <select aria-label={t('stats.scope')} value={selectedJob?.id || 'all'} onChange={event => setScope(event.target.value)}>
            <option value="all">{t('stats.all')}</option>
            {measuredJobs.map(job => <option key={job.id} value={job.id}>{job.claim}</option>)}
          </select>
        )}
      </div>
      {!rows.length ? <p className="stats-note">{t('stats.empty')}</p> : (
        <>
          {elapsed > 0 && (
            <p className="stats-elapsed"><span>{t(chosenJobs.length > 1 ? 'stats.longest' : 'stats.elapsed')}</span> <strong>{duration(elapsed, format)}</strong></p>
          )}
          <div className="stats-charts">
            <Pie rows={rows} field="duration" total={totalDuration} title={t('stats.time')}
              value={duration(totalDuration, format)} empty={t('stats.empty')} />
            <Pie rows={rows} field="tokens" total={totalTokens} title={t('stats.tokens')}
              value={format(totalTokens)} empty={t('stats.noTokens')} />
          </div>
          <table className="stats-table">
            <thead><tr><th scope="col">{t('stats.stage')}</th><th scope="col">{t('stats.duration')}</th><th scope="col">Token</th></tr></thead>
            <tbody>{rows.map(row => (
              <tr key={row.name}>
                <th scope="row"><span className="stats-swatch" style={{ backgroundColor: row.color }} />{t(`stats.stage.${row.name}`)}</th>
                <td>{row.duration > 0 ? duration(row.duration, format) : '—'} <small>{row.duration > 0 && percent(row.duration, totalDuration)}</small></td>
                <td>{row.tokens > 0 ? format(row.tokens) : '—'} <small>{row.tokens > 0 && percent(row.tokens, totalTokens)}</small></td>
              </tr>
            ))}</tbody>
          </table>
          <p className="stats-note">{t('stats.note')}</p>
        </>
      )}
    </div>
  );
}
