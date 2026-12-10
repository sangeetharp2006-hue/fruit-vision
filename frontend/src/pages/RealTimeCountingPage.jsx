import React, { useMemo, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  ArrowRightLeft,
  CheckCircle2,
  Clock,
  Layers,
  PackageCheck,
  Radar,
  RotateCcw,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../services/api';
import BoundaryControls from '../components/BoundaryControls';
import FruitCountCards from '../components/FruitCountCards';
import ProcessingCanvas from '../components/ProcessingCanvas';
import StatusBadge from '../components/StatusBadge';

export default function RealTimeCountingPage({
  liveStats,
  liveFrame,
  onBoundaryChange,
  onBoundarySave,
}) {
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const procStatus = liveStats?.status || 'idle';
  const isActiveSession = procStatus === 'running' || procStatus === 'paused';
  const summary = liveStats?.summary || {
    total_detected: 0,
    total_counted: 0,
    currently_on_conveyor: 0,
    total_categories: 0,
  };
  const activeTracks = liveStats?.active_tracks || [];
  const liveActivity = liveStats?.live_activity || [];
  const timeline = liveStats?.charts?.timeline || [];
  const categoryStats = liveStats?.category_stats || [];

  const beforeBoundaryTracks = useMemo(
    () => activeTracks.filter((t) => !t.counted && t.region === 'detection'),
    [activeTracks]
  );

  const countedActiveTracks = useMemo(
    () => activeTracks.filter((t) => t.counted),
    [activeTracks]
  );

  const handleReset = async () => {
    setBusy(true);
    setError('');
    try {
      await api.resetProcessing();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      <div className="page-header" style={{ marginBottom: 0 }}>
        <h1 className="page-title">Real-Time Counting</h1>
        <div className="btn-group">
          <StatusBadge status={procStatus} />
          <button
            type="button"
            className="btn btn-outline"
            onClick={handleReset}
            disabled={isActiveSession || busy}
          >
            <RotateCcw size={15} /> Reset Session
          </button>
        </div>
      </div>

      {error && (
        <div className="alert alert-error" style={{ marginBottom: 0 }}>
          <AlertTriangle size={18} />
          <span>{error}</span>
        </div>
      )}

      <div className="grid-4">
        <div className="card stat-card">
          <div className="stat-header">
            <span>Total Counted (Session)</span>
            <span className="stat-icon" style={{ background: '#DCFCE7', color: '#16A34A' }}>
              <PackageCheck size={17} />
            </span>
          </div>
          <div className="stat-value mono">{summary.total_counted ?? 0}</div>
        </div>

        <div className="card stat-card">
          <div className="stat-header">
            <span>Detected Before Boundary</span>
            <span className="stat-icon" style={{ background: '#DBEAFE', color: '#2563EB' }}>
              <Radar size={17} />
            </span>
          </div>
          <div className="stat-value mono">{beforeBoundaryTracks.length}</div>
        </div>

        <div className="card stat-card">
          <div className="stat-header">
            <span>Crossed & Confirmed</span>
            <span className="stat-icon" style={{ background: '#E0F2FE', color: '#0284C7' }}>
              <CheckCircle2 size={17} />
            </span>
          </div>
          <div className="stat-value mono">{countedActiveTracks.length}</div>
        </div>

        <div className="card stat-card">
          <div className="stat-header">
            <span>Session Frames / FPS</span>
            <span className="stat-icon" style={{ background: '#FEF3C7', color: '#D97706' }}>
              <Layers size={17} />
            </span>
          </div>
          <div className="stat-value mono" style={{ fontSize: '1.35rem' }}>
            {liveStats?.frames_processed || 0} <span style={{ fontSize: '0.85rem', color: 'var(--text-secondary)' }}>@ {liveStats?.fps || 0} FPS</span>
          </div>
        </div>
      </div>

      <div className="monitor-grid">
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.15rem' }}>
          <ProcessingCanvas
            frameSrc={liveFrame}
            boundary={liveStats?.boundary}
            showPreviewOverlay={false}
            status={procStatus}
            fps={liveStats?.fps || 0}
            processingTimeSec={liveStats?.processing_time_sec || 0}
            progressPct={liveStats?.progress_pct || 0}
            inputSourceLabel={liveStats?.input_source_label || 'Standby'}
          />

          <BoundaryControls
            boundary={liveStats?.boundary}
            onChange={onBoundaryChange}
            onSave={onBoundarySave}
          />
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.15rem' }}>
          <div className="card">
            <div className="card-title" style={{ justifyContent: 'space-between' }}>
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.5rem' }}>
                <Activity size={18} color="#2563EB" />
                Live Counting Graph
              </span>
              <span className="badge badge-info">
                Mode: {liveStats?.boundary?.counting_mode === 'boundary_crossing' ? 'Boundary Crossing' : 'Every Detected'}
              </span>
            </div>
            <div style={{ width: '100%', height: 225 }}>
              {timeline.length > 0 ? (
                <ResponsiveContainer>
                  <AreaChart data={timeline}>
                    <defs>
                      <linearGradient id="rtCountGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#2563EB" stopOpacity={0.32} />
                        <stop offset="95%" stopColor="#2563EB" stopOpacity={0.02} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis dataKey="time" stroke="#64748B" fontSize={11} />
                    <YAxis stroke="#64748B" fontSize={11} allowDecimals={false} />
                    <Tooltip contentStyle={{ background: '#FFFFFF', border: '1px solid #BFDBFE', borderRadius: '8px' }} />
                    <Area
                      type="monotone"
                      dataKey="total_counted"
                      name="Total Counted"
                      stroke="#2563EB"
                      strokeWidth={2.5}
                      fillOpacity={1}
                      fill="url(#rtCountGrad)"
                      isAnimationActive={false}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              ) : (
                <div style={{ height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--text-muted)' }}>
                  Start Live Camera or Video Processing to stream live count progression.
                </div>
              )}
            </div>
          </div>

          <div className="card">
            <div className="card-title" style={{ justifyContent: 'space-between' }}>
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.5rem' }}>
                <ArrowRightLeft size={18} color="#2563EB" />
                Active Tracked Fruits (Zone & Anti-Duplicate State)
              </span>
              <span className="mono" style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                {activeTracks.length} tracked
              </span>
            </div>
            <div className="table-wrap" style={{ maxHeight: 230 }}>
              <table>
                <thead>
                  <tr>
                    <th>Track ID</th>
                    <th>Fruit</th>
                    <th>Confidence</th>
                    <th>Boundary Zone</th>
                    <th>Count Status</th>
                  </tr>
                </thead>
                <tbody>
                  {activeTracks.length === 0 ? (
                    <tr>
                      <td colSpan={5} style={{ textAlign: 'center', color: 'var(--text-muted)' }}>
                        No active fruit tracks on frame.
                      </td>
                    </tr>
                  ) : (
                    activeTracks.map((t) => (
                      <tr key={t.track_id}>
                        <td className="mono">#{t.track_id}</td>
                        <td style={{ textTransform: 'capitalize', fontWeight: 600 }}>{t.category}</td>
                        <td className="mono">{Math.round((t.confidence || 0) * 100)}%</td>
                        <td>
                          <span className={`badge ${t.region === 'counting' ? 'badge-success' : 'badge-info'}`}>
                            {t.region === 'counting' ? 'Counting Zone' : 'Before Boundary'}
                          </span>
                        </td>
                        <td>
                          <StatusBadge status={t.counted ? 'completed' : 'idle'} label={t.counted ? 'Counted Once' : 'Pending'} />
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>

      <FruitCountCards categoryStats={categoryStats} title="Fruit-Wise Session Counts" />

      <div className="card">
        <div className="card-title" style={{ justifyContent: 'space-between' }}>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.5rem' }}>
            <Clock size={18} color="#2563EB" />
            Timestamped Counting Events (Session {liveStats?.session_id ? liveStats.session_id.slice(0, 8) : 'Standby'})
          </span>
          <span style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
            Unique Track IDs guarantee zero duplicate counting
          </span>
        </div>
        <div className="table-wrap" style={{ maxHeight: 280 }}>
          <table>
            <thead>
              <tr>
                <th>Event #</th>
                <th>Track ID</th>
                <th>Fruit Category</th>
                <th>Confidence</th>
                <th>Frame</th>
                <th>Timestamp</th>
              </tr>
            </thead>
            <tbody>
              {liveActivity.length === 0 ? (
                <tr>
                  <td colSpan={6} style={{ textAlign: 'center', color: 'var(--text-muted)' }}>
                    No counting events emitted in this session yet.
                  </td>
                </tr>
              ) : (
                liveActivity.map((ev, idx) => (
                  <tr key={`${ev.track_id}-${idx}`}>
                    <td className="mono">{liveActivity.length - idx}</td>
                    <td className="mono">#{ev.track_id}</td>
                    <td style={{ textTransform: 'capitalize', fontWeight: 600 }}>{ev.category}</td>
                    <td className="mono">{Math.round((ev.confidence || 0) * 100)}%</td>
                    <td className="mono">{ev.frame_number}</td>
                    <td className="mono">{ev.timestamp ? new Date(ev.timestamp).toLocaleTimeString() : '—'}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
