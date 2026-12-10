import React from 'react';
import { Activity, Layers, PackageCheck, Radar } from 'lucide-react';

export default function SummaryCards({ summary }) {
  const s = summary || {
    total_detected: 0,
    total_counted: 0,
    currently_on_conveyor: 0,
    total_categories: 0,
  };

  return (
    <div className="grid-4">
      <div className="stat-card">
        <div className="stat-card-top">
          <span className="stat-label">Total Detected</span>
          <div className="stat-icon-box">
            <Radar size={18} />
          </div>
        </div>
        <div className="stat-value" style={{ color: '#2563EB' }}>
          {s.total_detected}
        </div>
      </div>

      <div className="stat-card">
        <div className="stat-card-top">
          <span className="stat-label">Total Counted</span>
          <div className="stat-icon-box" style={{ color: '#16A34A', borderColor: '#BBF7D0' }}>
            <PackageCheck size={18} />
          </div>
        </div>
        <div className="stat-value" style={{ color: '#16A34A' }}>
          {s.total_counted}
        </div>
      </div>

      <div className="stat-card">
        <div className="stat-card-top">
          <span className="stat-label">On Conveyor</span>
          <div className="stat-icon-box" style={{ color: '#0284C7' }}>
            <Activity size={18} />
          </div>
        </div>
        <div className="stat-value" style={{ color: '#0284C7' }}>
          {s.currently_on_conveyor}
        </div>
      </div>

      <div className="stat-card">
        <div className="stat-card-top">
          <span className="stat-label">Fruit Categories</span>
          <div className="stat-icon-box" style={{ color: '#F59E0B', borderColor: '#FDE68A' }}>
            <Layers size={18} />
          </div>
        </div>
        <div className="stat-value" style={{ color: '#D97706' }}>
          {s.total_categories}
        </div>
      </div>
    </div>
  );
}
