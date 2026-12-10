import React, { useEffect, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  BarChart3,
  Clock,
  Download,
  Eye,
  FileSpreadsheet,
  FileText,
  Layers,
  PackageCheck,
  Radar,
  RefreshCw,
  Search,
  Trash2,
  X,
} from 'lucide-react';
import { api } from '../services/api';
import StatusBadge from '../components/StatusBadge';

const PERIODS = [
  { key: 'daily', label: 'Daily Report' },
  { key: 'weekly', label: 'Weekly Report' },
  { key: 'monthly', label: 'Monthly Report' },
  { key: 'yearly', label: 'Yearly Report' },
  { key: 'session', label: 'Session-Wise Report' },
];

export default function ReportsPage() {
  const [period, setPeriod] = useState('daily');
  const [inputSource, setInputSource] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [search, setSearch] = useState('');
  const [report, setReport] = useState(null);
  const [selectedSession, setSelectedSession] = useState(null);
  const [selectedPeriodRow, setSelectedPeriodRow] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const loadReports = async (recordAudit = false) => {
    setLoading(true);
    setError('');
    try {
      const data = await api.getReports(period, inputSource, {
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        search: search || undefined,
        record_audit: recordAudit,
      });
      setReport(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadReports(false);
  }, [period, inputSource]);

  const handleDownloadReport = (format) => {
    const url = api.getReportDownloadUrl(period, format, inputSource, {
      date_from: dateFrom || undefined,
      date_to: dateTo || undefined,
      search: search || undefined,
    });
    const a = document.createElement('a');
    a.href = url;
    a.download = `fruitvision_${period}_report.${format}`;
    a.click();
  };

  const handleDownloadSession = (sessionId, format) => {
    const url = api.getSessionDownloadUrl(sessionId, format);
    const a = document.createElement('a');
    a.href = url;
    a.download = `fruitvision_session_${sessionId.slice(0, 8)}.${format}`;
    a.click();
  };

  const handleViewSession = async (sessionId) => {
    setError('');
    try {
      const detail = await api.getSessionDetail(sessionId);
      setSelectedSession(detail);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleDeleteSession = async (sessionId) => {
    setError('');
    try {
      await api.deleteSession(sessionId);
      if (selectedSession?.session_id === sessionId) {
        setSelectedSession(null);
      }
      await loadReports(false);
    } catch (err) {
      setError(err.message);
    }
  };

  const totals = report?.totals || {
    sessions_count: 0,
    total_detected: 0,
    total_counted: 0,
    processing_time_sec: 0,
    fruit_counts: {},
  };
  const rows = report?.rows || [];

  const chartData = rows
    .slice(0, 12)
    .reverse()
    .map((r) => ({
      label: r.label?.length > 18 ? `${r.label.slice(0, 18)}…` : r.label,
      Detected: r.total_detected,
      Counted: r.total_counted,
    }));

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      <div className="page-header" style={{ marginBottom: 0 }}>
        <h1 className="page-title">Reports</h1>

        <div className="btn-group">
          <button type="button" className="btn btn-outline" onClick={() => loadReports(true)} disabled={loading}>
            <RefreshCw size={15} /> Generate Report
          </button>
          <button type="button" className="btn btn-primary" onClick={() => handleDownloadReport('pdf')}>
            <FileText size={15} /> Export PDF
          </button>
          <button type="button" className="btn btn-outline" onClick={() => handleDownloadReport('csv')}>
            <FileSpreadsheet size={15} /> Export CSV
          </button>
          <button type="button" className="btn btn-outline" onClick={() => handleDownloadReport('json')}>
            <Download size={15} /> Export JSON
          </button>
        </div>
      </div>

      {error && (
        <div className="alert alert-error" style={{ marginBottom: 0 }}>
          <span>{error}</span>
        </div>
      )}

      <div className="card">
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.85rem', alignItems: 'flex-end', justifyContent: 'space-between' }}>
          <div className="segmented-control" style={{ flexWrap: 'wrap' }}>
            {PERIODS.map((p) => (
              <button
                key={p.key}
                type="button"
                className={`segmented-btn${period === p.key ? ' active' : ''}`}
                onClick={() => setPeriod(p.key)}
              >
                {p.label}
              </button>
            ))}
          </div>

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.65rem', alignItems: 'center' }}>
            <div style={{ position: 'relative' }}>
              <Search size={14} color="#64748B" style={{ position: 'absolute', left: '0.65rem', top: '50%', transform: 'translateY(-50%)' }} />
              <input
                type="text"
                className="form-input"
                style={{ width: 190, paddingLeft: '2rem', paddingTop: '0.42rem', paddingBottom: '0.42rem' }}
                placeholder="Search file or fruit..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && loadReports(true)}
              />
            </div>

            <input
              type="date"
              className="form-input"
              style={{ width: 'auto', padding: '0.4rem 0.65rem' }}
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
              title="From date"
            />
            <input
              type="date"
              className="form-input"
              style={{ width: 'auto', padding: '0.4rem 0.65rem' }}
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
              title="To date"
            />

            <select
              className="form-select"
              style={{ width: 'auto', minWidth: 165, padding: '0.44rem 0.7rem' }}
              value={inputSource}
              onChange={(e) => setInputSource(e.target.value)}
            >
              <option value="">All Sources</option>
              <option value="camera">Live Camera</option>
              <option value="video">Video Processing</option>
              <option value="photo">Photo Processing</option>
            </select>

            <button
              type="button"
              className="btn btn-primary"
              style={{ padding: '0.45rem 0.85rem', fontSize: '0.82rem' }}
              onClick={() => loadReports(true)}
            >
              Apply
            </button>
          </div>
        </div>
      </div>

      <div className="grid-4">
        <div className="card stat-card">
          <div className="stat-header">
            <span>Sessions</span>
            <span className="stat-icon" style={{ background: '#DBEAFE', color: '#2563EB' }}>
              <Layers size={17} />
            </span>
          </div>
          <div className="stat-value mono">{totals.sessions_count}</div>
        </div>
        <div className="card stat-card">
          <div className="stat-header">
            <span>Total Detected</span>
            <span className="stat-icon" style={{ background: '#E0F2FE', color: '#0284C7' }}>
              <Radar size={17} />
            </span>
          </div>
          <div className="stat-value mono">{totals.total_detected}</div>
        </div>
        <div className="card stat-card">
          <div className="stat-header">
            <span>Total Counted</span>
            <span className="stat-icon" style={{ background: '#DCFCE7', color: '#16A34A' }}>
              <PackageCheck size={17} />
            </span>
          </div>
          <div className="stat-value mono">{totals.total_counted}</div>
        </div>
        <div className="card stat-card">
          <div className="stat-header">
            <span>Processing Duration</span>
            <span className="stat-icon" style={{ background: '#FEF3C7', color: '#D97706' }}>
              <Clock size={17} />
            </span>
          </div>
          <div className="stat-value mono">{totals.processing_time_sec}s</div>
        </div>
      </div>

      {chartData.length > 0 && (
        <div className="card">
          <div className="card-title">
            <BarChart3 size={18} color="#2563EB" />
            {PERIODS.find((p) => p.key === period)?.label} Trend
          </div>
          <div style={{ width: '100%', height: 240 }}>
            <ResponsiveContainer>
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="label" stroke="#64748B" fontSize={11} />
                <YAxis stroke="#64748B" fontSize={12} allowDecimals={false} />
                <Tooltip contentStyle={{ background: '#FFFFFF', border: '1px solid #BFDBFE', borderRadius: '8px' }} />
                <Legend />
                <Bar dataKey="Detected" fill="#38BDF8" radius={[5, 5, 0, 0]} isAnimationActive={false} />
                <Bar dataKey="Counted" fill="#2563EB" radius={[5, 5, 0, 0]} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      <div className="card">
        <div className="card-title">
          {PERIODS.find((p) => p.key === period)?.label} Breakdown
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>{period === 'session' ? 'Source / File' : 'Period'}</th>
                {period === 'session' && <th>Type</th>}
                {period === 'session' && <th>Status</th>}
                {period !== 'session' && <th>Sessions</th>}
                <th>Detected</th>
                <th>Counted</th>
                <th>Apple</th>
                <th>Orange</th>
                <th>Banana</th>
                <th>Mango</th>
                <th>Grapes</th>
                <th>FPS</th>
                <th>Duration</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {rows.length === 0 ? (
                <tr>
                  <td colSpan={period === 'session' ? 14 : 13} style={{ textAlign: 'center', color: 'var(--text-muted)' }}>
                    {loading ? 'Loading report records...' : 'No records match the current filters.'}
                  </td>
                </tr>
              ) : (
                rows.map((row) => {
                  const fc = row.fruit_counts || {};
                  return (
                    <tr key={row.period_key}>
                      <td style={{ fontWeight: 600 }}>{row.label}</td>
                      {period === 'session' && <td style={{ textTransform: 'capitalize' }}>{row.input_source}</td>}
                      {period === 'session' && (
                        <td>
                          <StatusBadge status={row.status} />
                        </td>
                      )}
                      {period !== 'session' && <td className="mono">{row.sessions_count}</td>}
                      <td className="mono">{row.total_detected}</td>
                      <td className="mono" style={{ fontWeight: 700, color: '#2563EB' }}>
                        {row.total_counted}
                      </td>
                      <td className="mono">{fc.apple ?? 0}</td>
                      <td className="mono">{fc.orange ?? 0}</td>
                      <td className="mono">{fc.banana ?? 0}</td>
                      <td className="mono">{fc.mango ?? 0}</td>
                      <td className="mono">{fc.grapes ?? 0}</td>
                      <td className="mono">{row.avg_fps}</td>
                      <td className="mono">{row.processing_time_sec}s</td>
                      <td>
                        {period === 'session' ? (
                          <div className="btn-group">
                            <button
                              type="button"
                              className="btn btn-outline"
                              style={{ padding: '0.28rem 0.55rem', fontSize: '0.75rem' }}
                              onClick={() => handleViewSession(row.session_id)}
                              title="Inspect session details"
                            >
                              <Eye size={13} />
                            </button>
                            <button
                              type="button"
                              className="btn btn-outline"
                              style={{ padding: '0.28rem 0.55rem', fontSize: '0.75rem' }}
                              onClick={() => handleDownloadSession(row.session_id, 'csv')}
                              title="Download session CSV"
                            >
                              <Download size={13} />
                            </button>
                            <button
                              type="button"
                              className="btn btn-outline"
                              style={{ padding: '0.28rem 0.55rem', fontSize: '0.75rem', color: '#DC2626' }}
                              onClick={() => handleDeleteSession(row.session_id)}
                              title="Delete session"
                            >
                              <Trash2 size={13} />
                            </button>
                          </div>
                        ) : (
                          <button
                            type="button"
                            className="btn btn-outline"
                            style={{ padding: '0.28rem 0.55rem', fontSize: '0.75rem' }}
                            onClick={() => setSelectedPeriodRow(row)}
                          >
                            <Eye size={13} /> Details
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {selectedSession && (
        <div className="card card-highlight">
          <div className="card-title" style={{ justifyContent: 'space-between' }}>
            <span>Session Detail — {selectedSession.video_filename || selectedSession.source_label}</span>
            <div className="btn-group">
              <button
                type="button"
                className="btn btn-outline"
                style={{ padding: '0.35rem 0.7rem', fontSize: '0.78rem' }}
                onClick={() => handleDownloadSession(selectedSession.session_id, 'csv')}
              >
                <Download size={14} /> Session CSV
              </button>
              <button
                type="button"
                className="btn btn-outline"
                style={{ padding: '0.35rem 0.7rem', fontSize: '0.78rem' }}
                onClick={() => handleDownloadSession(selectedSession.session_id, 'json')}
              >
                <Download size={14} /> Session JSON
              </button>
              <button
                type="button"
                className="btn btn-outline"
                style={{ padding: '0.35rem 0.6rem', fontSize: '0.78rem' }}
                onClick={() => setSelectedSession(null)}
              >
                <X size={14} />
              </button>
            </div>
          </div>

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.6rem', marginBottom: '0.85rem' }}>
            {Object.entries(selectedSession.fruit_counts || {}).map(([cat, cnt]) => (
              <span key={cat} className="badge badge-info" style={{ textTransform: 'capitalize' }}>
                {cat}: {cnt}
              </span>
            ))}
          </div>

          <div className="table-wrap" style={{ maxHeight: 240 }}>
            <table>
              <thead>
                <tr>
                  <th>Track ID</th>
                  <th>Fruit</th>
                  <th>Confidence</th>
                  <th>Frame</th>
                  <th>Timestamp</th>
                </tr>
              </thead>
              <tbody>
                {(selectedSession.counting_events || []).length === 0 ? (
                  <tr>
                    <td colSpan={5} style={{ textAlign: 'center', color: 'var(--text-muted)' }}>
                      No individual crossing events logged.
                    </td>
                  </tr>
                ) : (
                  selectedSession.counting_events.map((ev) => (
                    <tr key={ev.id}>
                      <td className="mono">#{ev.track_id}</td>
                      <td style={{ textTransform: 'capitalize', fontWeight: 600 }}>{ev.category}</td>
                      <td className="mono">{Math.round(ev.confidence * 100)}%</td>
                      <td className="mono">{ev.frame_number}</td>
                      <td className="mono">{ev.timestamp ? new Date(ev.timestamp).toLocaleString() : '—'}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {selectedPeriodRow && (
        <div className="modal-backdrop" onClick={() => setSelectedPeriodRow(null)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="card-title" style={{ justifyContent: 'space-between' }}>
              <span>Report Summary — {selectedPeriodRow.label}</span>
              <button type="button" className="btn btn-outline" style={{ padding: '0.3rem 0.5rem' }} onClick={() => setSelectedPeriodRow(null)}>
                <X size={15} />
              </button>
            </div>
            <div className="grid-2" style={{ gap: '0.75rem', marginBottom: '1rem' }}>
              <div className="card" style={{ padding: '0.75rem' }}>
                <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>SESSIONS</div>
                <div className="mono" style={{ fontSize: '1.35rem', fontWeight: 700 }}>{selectedPeriodRow.sessions_count}</div>
              </div>
              <div className="card" style={{ padding: '0.75rem' }}>
                <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>TOTAL COUNTED</div>
                <div className="mono" style={{ fontSize: '1.35rem', fontWeight: 700, color: '#2563EB' }}>{selectedPeriodRow.total_counted}</div>
              </div>
              <div className="card" style={{ padding: '0.75rem' }}>
                <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>TOTAL DETECTED</div>
                <div className="mono" style={{ fontSize: '1.35rem', fontWeight: 700 }}>{selectedPeriodRow.total_detected}</div>
              </div>
              <div className="card" style={{ padding: '0.75rem' }}>
                <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>PROCESSING TIME</div>
                <div className="mono" style={{ fontSize: '1.35rem', fontWeight: 700 }}>{selectedPeriodRow.processing_time_sec}s</div>
              </div>
            </div>
            <div style={{ fontWeight: 600, fontSize: '0.85rem', marginBottom: '0.5rem' }}>Category Counts</div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem' }}>
              {Object.entries(selectedPeriodRow.fruit_counts || {}).map(([cat, cnt]) => (
                <span key={cat} className="badge badge-info" style={{ textTransform: 'capitalize' }}>
                  {cat}: {cnt}
                </span>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
