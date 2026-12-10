import React, { useCallback, useEffect, useState } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  Eye,
  RefreshCw,
  Search,
  ShieldCheck,
  X,
} from 'lucide-react';
import { api } from '../services/api';
import StatusBadge from '../components/StatusBadge';

export default function AuditLogsPage({ user }) {
  const isAdmin = String(user?.role || 'operator').toLowerCase() === 'admin';

  const [data, setData] = useState({
    items: [],
    total: 0,
    page: 1,
    page_size: 20,
    total_pages: 1,
    available_modules: [],
    available_actions: [],
  });
  const [users, setUsers] = useState([]);
  const [search, setSearch] = useState('');
  const [userFilter, setUserFilter] = useState('all');
  const [moduleFilter, setModuleFilter] = useState('all');
  const [actionFilter, setActionFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [selectedLog, setSelectedLog] = useState(null);

  const loadLogs = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const params = {
        page,
        page_size: 15,
        ...(search ? { search } : {}),
        ...(isAdmin && userFilter !== 'all' ? { user: userFilter } : {}),
        ...(moduleFilter !== 'all' ? { module: moduleFilter } : {}),
        ...(actionFilter !== 'all' ? { action: actionFilter } : {}),
        ...(statusFilter !== 'all' ? { status: statusFilter } : {}),
        ...(dateFrom ? { date_from: dateFrom } : {}),
        ...(dateTo ? { date_to: dateTo } : {}),
      };
      const res = await api.getAuditLogs(params);
      setData(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [page, search, isAdmin, userFilter, moduleFilter, actionFilter, statusFilter, dateFrom, dateTo]);

  useEffect(() => {
    loadLogs();
  }, [loadLogs]);

  useEffect(() => {
    if (!isAdmin) return;
    api
      .listUsers()
      .then((res) => setUsers(res.users || []))
      .catch(() => {});
  }, [isAdmin]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      <div className="page-header" style={{ marginBottom: 0 }}>
        <h1 className="page-title">Audit Logs</h1>

        <button type="button" className="btn btn-outline" onClick={loadLogs} disabled={loading}>
          <RefreshCw size={15} /> Refresh
        </button>
      </div>

      {error && (
        <div className="alert alert-error" style={{ marginBottom: 0 }}>
          <span>{error}</span>
        </div>
      )}

      <div className="card">
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: '0.75rem', alignItems: 'end' }}>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">Search</label>
            <div style={{ position: 'relative' }}>
              <Search size={14} color="#64748B" style={{ position: 'absolute', left: '0.65rem', top: '50%', transform: 'translateY(-50%)' }} />
              <input
                type="text"
                className="form-input"
                style={{ paddingLeft: '2rem' }}
                placeholder="Description, log ID..."
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
              />
            </div>
          </div>

          {isAdmin && (
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label className="form-label">User Account</label>
              <select
                className="form-select"
                value={userFilter}
                onChange={(e) => {
                  setUserFilter(e.target.value);
                  setPage(1);
                }}
              >
                <option value="all">All Users</option>
                {users.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.username} ({u.role})
                  </option>
                ))}
              </select>
            </div>
          )}

          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">Module</label>
            <select
              className="form-select"
              value={moduleFilter}
              onChange={(e) => {
                setModuleFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="all">All Modules</option>
              {(data.available_modules || []).map((mod) => (
                <option key={mod} value={mod}>
                  {mod}
                </option>
              ))}
            </select>
          </div>

          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">Action</label>
            <select
              className="form-select"
              value={actionFilter}
              onChange={(e) => {
                setActionFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="all">All Actions</option>
              {(data.available_actions || []).map((act) => (
                <option key={act} value={act}>
                  {act}
                </option>
              ))}
            </select>
          </div>

          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">Status</label>
            <select
              className="form-select"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="all">All Statuses</option>
              <option value="Success">Success</option>
              <option value="Failed">Failed</option>
            </select>
          </div>

          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">From Date</label>
            <input
              type="date"
              className="form-input"
              value={dateFrom}
              onChange={(e) => {
                setDateFrom(e.target.value);
                setPage(1);
              }}
            />
          </div>

          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">To Date</label>
            <input
              type="date"
              className="form-input"
              value={dateTo}
              onChange={(e) => {
                setDateTo(e.target.value);
                setPage(1);
              }}
            />
          </div>
        </div>
      </div>

      <div className="card">
        <div className="card-title" style={{ justifyContent: 'space-between' }}>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.5rem' }}>
            <ShieldCheck size={18} color="#2563EB" />
            Recorded Activity ({data.total} entries)
          </span>
          <span className="badge badge-info">Read-Only Persistent Database Log</span>
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Timestamp</th>
                <th>User</th>
                <th>Action</th>
                <th>Module</th>
                <th>Description</th>
                <th>Status</th>
                <th>Details</th>
              </tr>
            </thead>
            <tbody>
              {data.items.length === 0 ? (
                <tr>
                  <td colSpan={7} style={{ textAlign: 'center', color: 'var(--text-muted)' }}>
                    {loading ? 'Loading audit trail...' : 'No audit events match the active filters.'}
                  </td>
                </tr>
              ) : (
                data.items.map((item) => (
                  <tr key={item.id}>
                    <td className="mono" style={{ whiteSpace: 'nowrap', fontSize: '0.78rem' }}>
                      {item.created_at ? new Date(item.created_at).toLocaleString() : '—'}
                    </td>
                    <td>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                        <span style={{ fontWeight: 600 }}>{item.username}</span>
                        <span className={`role-pill${item.user_role === 'admin' ? ' admin' : ''}`}>
                          {item.user_role}
                        </span>
                      </div>
                    </td>
                    <td className="mono" style={{ fontSize: '0.78rem', fontWeight: 600 }}>
                      {item.action}
                    </td>
                    <td>{item.module}</td>
                    <td style={{ maxWidth: 340 }}>{item.description}</td>
                    <td>
                      <StatusBadge
                        status={item.status === 'Success' ? 'completed' : 'error'}
                        label={item.status}
                      />
                    </td>
                    <td>
                      <button
                        type="button"
                        className="btn btn-outline"
                        style={{ padding: '0.26rem 0.55rem', fontSize: '0.75rem' }}
                        onClick={() => setSelectedLog(item)}
                      >
                        <Eye size={13} /> View
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '0.9rem', fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
          <span>
            Page <strong>{data.page}</strong> of <strong>{data.total_pages}</strong>
          </span>
          <div className="btn-group">
            <button
              type="button"
              className="btn btn-outline"
              style={{ padding: '0.35rem 0.7rem' }}
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              <ChevronLeft size={14} /> Prev
            </button>
            <button
              type="button"
              className="btn btn-outline"
              style={{ padding: '0.35rem 0.7rem' }}
              disabled={page >= data.total_pages}
              onClick={() => setPage((p) => p + 1)}
            >
              Next <ChevronRight size={14} />
            </button>
          </div>
        </div>
      </div>

      {selectedLog && (
        <div className="modal-backdrop" onClick={() => setSelectedLog(null)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="card-title" style={{ justifyContent: 'space-between' }}>
              <span>Audit Event Details</span>
              <button
                type="button"
                className="btn btn-outline"
                style={{ padding: '0.3rem 0.5rem' }}
                onClick={() => setSelectedLog(null)}
              >
                <X size={15} />
              </button>
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '140px 1fr', gap: '0.6rem 0.9rem', fontSize: '0.86rem' }}>
              <div style={{ color: 'var(--text-muted)', fontWeight: 600 }}>Log ID</div>
              <div className="mono">{selectedLog.id}</div>

              <div style={{ color: 'var(--text-muted)', fontWeight: 600 }}>Timestamp</div>
              <div className="mono">{selectedLog.created_at ? new Date(selectedLog.created_at).toLocaleString() : '—'}</div>

              <div style={{ color: 'var(--text-muted)', fontWeight: 600 }}>Username</div>
              <div>{selectedLog.username} ({selectedLog.user_role})</div>

              <div style={{ color: 'var(--text-muted)', fontWeight: 600 }}>User ID</div>
              <div className="mono">{selectedLog.user_id || 'System'}</div>

              <div style={{ color: 'var(--text-muted)', fontWeight: 600 }}>Module</div>
              <div>{selectedLog.module}</div>

              <div style={{ color: 'var(--text-muted)', fontWeight: 600 }}>Action</div>
              <div className="mono">{selectedLog.action}</div>

              <div style={{ color: 'var(--text-muted)', fontWeight: 600 }}>Status</div>
              <div>
                <StatusBadge
                  status={selectedLog.status === 'Success' ? 'completed' : 'error'}
                  label={selectedLog.status}
                />
              </div>

              <div style={{ color: 'var(--text-muted)', fontWeight: 600 }}>Record / Session</div>
              <div className="mono">{selectedLog.record_id || '—'}</div>

              <div style={{ color: 'var(--text-muted)', fontWeight: 600 }}>Description</div>
              <div>{selectedLog.description}</div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
