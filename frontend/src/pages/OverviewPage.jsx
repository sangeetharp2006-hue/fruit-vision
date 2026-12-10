import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  BarChart3,
  Camera,
  CheckCircle2,
  Cpu,
  FileVideo,
  Image as ImageIcon,
  Layers,
  PackageCheck,
  Radar,
  RefreshCw,
  ShieldCheck,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../services/api';
import StatusBadge from '../components/StatusBadge';

const FRUIT_KEYS = ['apple', 'orange', 'banana', 'mango', 'grapes', 'other'];

export default function OverviewPage({ liveStats, cameraStatus }) {
  const [overview, setOverview] = useState(null);
  const [statView, setStatView] = useState('daily'); // 'daily' | 'weekly'
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadOverview = useCallback(async () => {
    setError('');
    try {
      const data = await api.getOverview();
      setOverview(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadOverview();
  }, [loadOverview, liveStats?.status, liveStats?.session_id]);

  const summary = overview?.summary || {
    total_detected: 0,
    total_counted: 0,
    active_cameras: cameraStatus?.connected ? 1 : 0,
    videos_processed: 0,
    images_processed: 0,
    total_sessions: 0,
  };

  const fruitDistribution = overview?.fruit_distribution || {};
  const fruitChartData = FRUIT_KEYS.map((k) => ({
    category: k.charAt(0).toUpperCase() + k.slice(1),
    Counted: fruitDistribution[k] || 0,
  }));

  const statsSeries = (statView === 'weekly' ? overview?.weekly_stats : overview?.daily_stats) || [];
  const timeSeriesData = statsSeries.map((row) => ({
    label: row.label,
    Detected: row.total_detected,
    Counted: row.total_counted,
    Sessions: row.sessions_count,
  }));

  const sysHealth = overview?.system_health || {
    status: 'healthy',
    pipeline_status: liveStats?.status || 'idle',
    model_name: 'yolov8n-seg.pt',
    model_loaded: false,
    device: 'cpu',
    conf_threshold: 0.2,
    iou_threshold: 0.45,
  };

  const camState = overview?.camera_status || cameraStatus || { connected: false, status: 'disconnected' };
  const recentActivities = overview?.recent_activities || [];
  const recentReports = overview?.recent_reports || [];

  const kpis = [
    {
      label: 'Total Fruits Detected',
      value: summary.total_detected ?? 0,
      icon: Radar,
      bg: '#DBEAFE',
      color: '#2563EB',
    },
    {
      label: 'Total Fruits Counted',
      value: summary.total_counted ?? 0,
      icon: PackageCheck,
      bg: '#DCFCE7',
      color: '#16A34A',
    },
    {
      label: 'Currently Active Cameras',
      value: cameraStatus?.connected ? 1 : summary.active_cameras ?? 0,
      icon: Camera,
      bg: '#E0F2FE',
      color: '#0284C7',
    },
    {
      label: 'Videos Processed',
      value: summary.videos_processed ?? 0,
      icon: FileVideo,
      bg: '#EDE9FE',
      color: '#7C3AED',
    },
    {
      label: 'Images Processed',
      value: summary.images_processed ?? 0,
      icon: ImageIcon,
      bg: '#FEF3C7',
      color: '#D97706',
    },
    {
      label: 'Total Processing Sessions',
      value: summary.total_sessions ?? 0,
      icon: Layers,
      bg: '#E0F2FE',
      color: '#0369A1',
    },
  ];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      <div className="page-header" style={{ marginBottom: 0 }}>
        <h1 className="page-title">Overview</h1>
        <div className="btn-group">
          <button type="button" className="btn btn-outline" onClick={loadOverview} disabled={loading}>
            <RefreshCw size={15} /> Refresh
          </button>
          <Link to="/live" className="btn btn-primary">
            <Camera size={15} /> Live Camera
          </Link>
          <Link to="/video" className="btn btn-outline">
            <FileVideo size={15} /> Video Processing
          </Link>
          <Link to="/photo" className="btn btn-outline">
            <ImageIcon size={15} /> Photo Processing
          </Link>
        </div>
      </div>

      {error && (
        <div className="alert alert-error" style={{ marginBottom: 0 }}>
          <span>{error}</span>
        </div>
      )}

      <div className="grid-6">
        {kpis.map(({ label, value, icon: Icon, bg, color }) => (
          <div key={label} className="card stat-card">
            <div className="stat-header">
              <span>{label}</span>
              <span className="stat-icon" style={{ background: bg, color }}>
                <Icon size={17} />
              </span>
            </div>
            <div className="stat-value mono">{value}</div>
          </div>
        ))}
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-title" style={{ justifyContent: 'space-between' }}>
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.5rem' }}>
              <Activity size={18} color="#2563EB" />
              {statView === 'weekly' ? 'Weekly' : 'Daily'} Processing Statistics
            </span>
            <div className="segmented-control">
              <button
                type="button"
                className={`segmented-btn${statView === 'daily' ? ' active' : ''}`}
                onClick={() => setStatView('daily')}
              >
                Daily
              </button>
              <button
                type="button"
                className={`segmented-btn${statView === 'weekly' ? ' active' : ''}`}
                onClick={() => setStatView('weekly')}
              >
                Weekly
              </button>
            </div>
          </div>
          <div style={{ width: '100%', height: 255 }}>
            {timeSeriesData.length > 0 ? (
              <ResponsiveContainer>
                <AreaChart data={timeSeriesData}>
                  <defs>
                    <linearGradient id="overviewGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#2563EB" stopOpacity={0.3} />
                      <stop offset="95%" stopColor="#2563EB" stopOpacity={0.02} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="label" stroke="#64748B" fontSize={11} />
                  <YAxis stroke="#64748B" fontSize={12} allowDecimals={false} />
                  <Tooltip contentStyle={{ background: '#FFFFFF', border: '1px solid #BFDBFE', borderRadius: '8px' }} />
                  <Legend />
                  <Area
                    type="monotone"
                    dataKey="Detected"
                    stroke="#38BDF8"
                    strokeWidth={2}
                    fillOpacity={0.1}
                    fill="#38BDF8"
                    isAnimationActive={false}
                  />
                  <Area
                    type="monotone"
                    dataKey="Counted"
                    stroke="#2563EB"
                    strokeWidth={2.5}
                    fillOpacity={1}
                    fill="url(#overviewGrad)"
                    isAnimationActive={false}
                  />
                </AreaChart>
              </ResponsiveContainer>
            ) : (
              <div style={{ height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--text-muted)' }}>
                No historical processing sessions recorded yet.
              </div>
            )}
          </div>
        </div>

        <div className="card">
          <div className="card-title">
            <BarChart3 size={18} color="#2563EB" />
            Fruit-Count Analytics by Category
          </div>
          <div style={{ width: '100%', height: 255 }}>
            <ResponsiveContainer>
              <BarChart data={fruitChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="category" stroke="#64748B" fontSize={12} />
                <YAxis stroke="#64748B" fontSize={12} allowDecimals={false} />
                <Tooltip contentStyle={{ background: '#FFFFFF', border: '1px solid #BFDBFE', borderRadius: '8px' }} />
                <Bar dataKey="Counted" fill="#2563EB" radius={[6, 6, 0, 0]} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-title" style={{ justifyContent: 'space-between' }}>
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.5rem' }}>
              <Camera size={18} color="#2563EB" />
              Camera Connection Status
            </span>
            <StatusBadge
              status={camState.connected ? 'connected' : 'disconnected'}
              label={camState.connected ? 'Connected' : 'Disconnected'}
            />
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: '0.75rem', fontSize: '0.84rem' }}>
            <div style={{ padding: '0.65rem', background: 'var(--bg-primary)', borderRadius: 'var(--radius-sm)' }}>
              <div style={{ color: 'var(--text-muted)', fontSize: '0.72rem' }}>ACTIVE SOURCE</div>
              <div style={{ fontWeight: 700, marginTop: '0.15rem' }}>{camState.label || 'No Camera Connected'}</div>
            </div>
            <div style={{ padding: '0.65rem', background: 'var(--bg-primary)', borderRadius: 'var(--radius-sm)' }}>
              <div style={{ color: 'var(--text-muted)', fontSize: '0.72rem' }}>STREAM SPECS</div>
              <div className="mono" style={{ fontWeight: 700, marginTop: '0.15rem' }}>
                {camState.connected ? `${camState.width}x${camState.height} @ ${camState.fps} FPS` : 'Standby'}
              </div>
            </div>
          </div>
          <div style={{ marginTop: '0.85rem', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
              {camState.locked_by_session ? `Locked by session ${String(camState.locked_by_session).slice(0, 8)}` : 'Ready for assignment'}
            </span>
            <Link to="/live" className="btn btn-outline" style={{ padding: '0.35rem 0.75rem', fontSize: '0.8rem' }}>
              Manage Camera
            </Link>
          </div>
        </div>

        <div className="card">
          <div className="card-title" style={{ justifyContent: 'space-between' }}>
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.5rem' }}>
              <Cpu size={18} color="#16A34A" />
              System Health Status
            </span>
            <StatusBadge
              status={sysHealth.status === 'healthy' ? 'online' : 'error'}
              label={sysHealth.status === 'healthy' ? 'Operational' : 'Degraded'}
            />
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: '0.65rem', fontSize: '0.82rem' }}>
            <div style={{ padding: '0.6rem', background: 'var(--bg-primary)', borderRadius: 'var(--radius-sm)' }}>
              <div style={{ color: 'var(--text-muted)', fontSize: '0.72rem' }}>MODEL ENGINE</div>
              <div className="mono" style={{ fontWeight: 700, marginTop: '0.15rem' }}>{sysHealth.model_name}</div>
            </div>
            <div style={{ padding: '0.6rem', background: 'var(--bg-primary)', borderRadius: 'var(--radius-sm)' }}>
              <div style={{ color: 'var(--text-muted)', fontSize: '0.72rem' }}>COMPUTE DEVICE</div>
              <div className="mono" style={{ fontWeight: 700, marginTop: '0.15rem', textTransform: 'uppercase' }}>
                {sysHealth.device}
              </div>
            </div>
            <div style={{ padding: '0.6rem', background: 'var(--bg-primary)', borderRadius: 'var(--radius-sm)' }}>
              <div style={{ color: 'var(--text-muted)', fontSize: '0.72rem' }}>THRESHOLDS</div>
              <div className="mono" style={{ fontWeight: 700, marginTop: '0.15rem' }}>
                Conf {sysHealth.conf_threshold} · IoU {sysHealth.iou_threshold}
              </div>
            </div>
          </div>
          <div style={{ marginTop: '0.85rem', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
              <CheckCircle2 size={14} color="#16A34A" /> Pipeline state: <strong>{sysHealth.pipeline_status}</strong>
            </span>
            <Link to="/settings" className="btn btn-outline" style={{ padding: '0.35rem 0.75rem', fontSize: '0.8rem' }}>
              Tune Settings
            </Link>
          </div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-title" style={{ justifyContent: 'space-between' }}>
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.5rem' }}>
              <ShieldCheck size={18} color="#2563EB" />
              Recent Processing Activities
            </span>
            <Link to="/counting" style={{ fontSize: '0.8rem', color: 'var(--accent-primary)', fontWeight: 600 }}>
              Real-Time View →
            </Link>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Source</th>
                  <th>Type</th>
                  <th>Detected</th>
                  <th>Counted</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {recentActivities.length === 0 ? (
                  <tr>
                    <td colSpan={5} style={{ textAlign: 'center', color: 'var(--text-muted)' }}>
                      No processing sessions recorded yet.
                    </td>
                  </tr>
                ) : (
                  recentActivities.map((row) => (
                    <tr key={row.session_id}>
                      <td style={{ fontWeight: 600 }}>{row.video_filename || row.source_label}</td>
                      <td style={{ textTransform: 'capitalize' }}>{row.input_source}</td>
                      <td className="mono">{row.total_detected}</td>
                      <td className="mono" style={{ fontWeight: 700, color: '#2563EB' }}>
                        {row.total_counted}
                      </td>
                      <td>
                        <StatusBadge status={row.status} />
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card">
          <div className="card-title" style={{ justifyContent: 'space-between' }}>
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.5rem' }}>
              <BarChart3 size={18} color="#2563EB" />
              Recent Daily Reports
            </span>
            <Link to="/reports" style={{ fontSize: '0.8rem', color: 'var(--accent-primary)', fontWeight: 600 }}>
              All Reports →
            </Link>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Sessions</th>
                  <th>Detected</th>
                  <th>Counted</th>
                  <th>Duration</th>
                </tr>
              </thead>
              <tbody>
                {recentReports.length === 0 ? (
                  <tr>
                    <td colSpan={5} style={{ textAlign: 'center', color: 'var(--text-muted)' }}>
                      No report aggregates yet.
                    </td>
                  </tr>
                ) : (
                  recentReports.map((rep) => (
                    <tr key={rep.period_key}>
                      <td style={{ fontWeight: 600 }}>{rep.label}</td>
                      <td className="mono">{rep.sessions_count}</td>
                      <td className="mono">{rep.total_detected}</td>
                      <td className="mono" style={{ fontWeight: 700, color: '#2563EB' }}>
                        {rep.total_counted}
                      </td>
                      <td className="mono">{rep.processing_time_sec}s</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
