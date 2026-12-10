import React from 'react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import SummaryCards from './SummaryCards';
import FruitCountCards from './FruitCountCards';

const PIE_COLORS = ['#2563EB', '#16A34A', '#F59E0B', '#38BDF8', '#7C3AED', '#0EA5E9'];

const DEFAULT_CATEGORIES = [
  { key: 'apple', category: 'Apple', detected: 0, counted: 0 },
  { key: 'orange', category: 'Orange', detected: 0, counted: 0 },
  { key: 'banana', category: 'Banana', detected: 0, counted: 0 },
  { key: 'mango', category: 'Mango', detected: 0, counted: 0 },
  { key: 'grapes', category: 'Grapes', detected: 0, counted: 0 },
];

/**
 * Source-specific detection dashboard rendered inside Live Camera, Video Upload, or Photo Detect modules.
 * Isolates displayed stats strictly to the matching sourceType so each module opens its own dashboard.
 */
export default function ModuleDashboard({ sourceType, liveStats, title = 'Detection Dashboard' }) {
  const matchesSource = liveStats?.input_source === sourceType;
  const stats = matchesSource ? liveStats : null;

  const summary = stats?.summary || {
    total_detected: 0,
    total_counted: 0,
    currently_on_conveyor: 0,
    total_categories: 0,
  };
  const categoryStats =
    stats?.category_stats && stats.category_stats.length > 0
      ? stats.category_stats
      : DEFAULT_CATEGORIES;

  const barData = categoryStats.map((row) => ({
    category: row.category,
    Detected: row.detected,
    Counted: row.counted,
  }));
  const pieData = stats?.charts?.pie_data || [];
  const timelineData = stats?.charts?.timeline || [];
  const recentDetections = stats?.recent_detections || [];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      <SummaryCards summary={summary} />

      <FruitCountCards categoryStats={categoryStats} title={title} />

      <div className={sourceType === 'photo' ? 'grid-2' : 'grid-3'}>
        <div className="card">
          <div className="card-title">Fruit Chart</div>
          <div style={{ width: '100%', height: 225 }}>
            <ResponsiveContainer>
              <BarChart data={barData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="category" stroke="#64748B" fontSize={12} />
                <YAxis stroke="#64748B" fontSize={12} allowDecimals={false} />
                <Tooltip contentStyle={{ background: '#FFFFFF', border: '1px solid #BFDBFE', borderRadius: '8px' }} />
                <Legend />
                <Bar dataKey="Detected" fill="#38BDF8" radius={[5, 5, 0, 0]} isAnimationActive={false} />
                <Bar dataKey="Counted" fill="#2563EB" radius={[5, 5, 0, 0]} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card">
          <div className="card-title">Distribution</div>
          <div style={{ width: '100%', height: 225 }}>
            {pieData.length > 0 ? (
              <ResponsiveContainer>
                <PieChart>
                  <Pie
                    data={pieData}
                    dataKey="value"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    innerRadius={42}
                    outerRadius={76}
                    paddingAngle={3}
                    isAnimationActive={false}
                    label={({ name, percent }) => `${name} ${(percent * 100).toFixed(0)}%`}
                  >
                    {pieData.map((entry, idx) => (
                      <Cell key={entry.key || idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip contentStyle={{ background: '#FFFFFF', border: '1px solid #BFDBFE', borderRadius: '8px' }} />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <div style={{ height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--text-secondary)', fontSize: '0.86rem' }}>
                No data yet
              </div>
            )}
          </div>
        </div>

        {sourceType !== 'photo' && (
          <div className="card">
            <div className="card-title" style={{ justifyContent: 'space-between' }}>
              <span>Count Over Time</span>
              <span className="badge badge-info mono">Total: {summary.total_counted}</span>
            </div>
            <div style={{ width: '100%', height: 225 }}>
              {timelineData.length > 0 ? (
                <ResponsiveContainer>
                  <AreaChart data={timelineData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis dataKey="time" stroke="#64748B" fontSize={12} />
                    <YAxis stroke="#64748B" fontSize={12} allowDecimals={false} />
                    <Tooltip contentStyle={{ background: '#FFFFFF', border: '1px solid #BFDBFE', borderRadius: '8px' }} />
                    <Area
                      type="monotone"
                      dataKey="total_counted"
                      name="Total Count"
                      stroke="#2563EB"
                      fill="rgba(56, 189, 248, 0.24)"
                      strokeWidth={2.5}
                      isAnimationActive={false}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              ) : (
                <div style={{ height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--text-secondary)', fontSize: '0.86rem' }}>
                  No data yet
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      <div className="card">
        <div className="card-title">Recent Detections</div>
        <div className="table-wrap" style={{ maxHeight: 240, overflowY: 'auto' }}>
          {recentDetections.length === 0 ? (
            <div style={{ color: 'var(--text-secondary)', fontSize: '0.86rem' }}>No detections yet.</div>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>Tracking ID</th>
                  <th>Fruit Category</th>
                  <th>Confidence</th>
                  <th>Detection Status</th>
                  <th>Count Status</th>
                  <th>Timestamp</th>
                </tr>
              </thead>
              <tbody>
                {recentDetections.map((row, idx) => (
                  <tr key={`${row.track_id}-${row.status}-${idx}`}>
                    <td className="mono" style={{ fontWeight: 700, color: '#2563EB' }}>#{row.track_id}</td>
                    <td style={{ textTransform: 'capitalize', fontWeight: 600 }}>{row.category}</td>
                    <td className="mono">{Math.round((row.confidence || 0) * 100)}%</td>
                    <td>
                      <span className="badge badge-info">
                        {row.detection_status || (row.region === 'counting' ? 'Crossed' : 'Tracked')}
                      </span>
                    </td>
                    <td>
                      <span className={`badge ${(row.count_status || row.status) === 'Counted' ? 'badge-success' : 'badge-warn'}`}>
                        {row.count_status || (row.status === 'Counted' ? 'Counted' : 'Pending')}
                      </span>
                    </td>
                    <td className="mono" style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                      {row.timestamp ? new Date(row.timestamp).toLocaleTimeString() : '-'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  );
}
