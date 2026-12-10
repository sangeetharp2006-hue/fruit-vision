import React from 'react';

const STATUS_MAP = {
  connected: { cls: 'badge-success', text: 'Connected' },
  running: { cls: 'badge-success', text: 'Running' },
  online: { cls: 'badge-success', text: 'Online' },
  connecting: { cls: 'badge-info', text: 'Connecting' },
  paused: { cls: 'badge-warn', text: 'Paused' },
  completed: { cls: 'badge-info', text: 'Completed' },
  stopped: { cls: 'badge-neutral', text: 'Stopped' },
  idle: { cls: 'badge-neutral', text: 'Idle' },
  disconnected: { cls: 'badge-neutral', text: 'Disconnected' },
  offline: { cls: 'badge-danger', text: 'Offline' },
  error: { cls: 'badge-danger', text: 'Error' },
};

export default function StatusBadge({ status, label }) {
  const key = (status || 'idle').toLowerCase();
  const cfg = STATUS_MAP[key] || { cls: 'badge-neutral', text: status || 'Unknown' };
  return <span className={`badge ${cfg.cls}`}>{label || cfg.text}</span>;
}
