import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  KeyRound,
  Mail,
  Save,
  ShieldCheck,
  User,
  UserCircle,
} from 'lucide-react';
import { api, setStoredToken } from '../services/api';
import StatusBadge from '../components/StatusBadge';

export default function AccountPage({ user, onUserUpdated }) {
  const [fullName, setFullName] = useState(user?.full_name || '');
  const [email, setEmail] = useState(user?.email || '');
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');

  const [history, setHistory] = useState([]);
  const [profileBusy, setProfileBusy] = useState(false);
  const [passwordBusy, setPasswordBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    setFullName(user?.full_name || '');
    setEmail(user?.email || '');
  }, [user]);

  const loadPersonalHistory = async () => {
    try {
      const res = await api.getAuditLogs({ page: 1, page_size: 12, user: user?.id });
      setHistory(res.items || []);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadPersonalHistory();
  }, [user?.id]);

  const handleSaveProfile = async (e) => {
    e.preventDefault();
    setProfileBusy(true);
    setError('');
    setNotice('');
    try {
      const res = await api.updateProfile({ full_name: fullName, email });
      if (res.access_token) {
        setStoredToken(res.access_token);
      }
      if (res.user && onUserUpdated) {
        onUserUpdated(res.user);
      }
      setNotice('Profile details updated and logged to your audit history.');
      await loadPersonalHistory();
    } catch (err) {
      setError(err.message);
    } finally {
      setProfileBusy(false);
    }
  };

  const handleChangePassword = async (e) => {
    e.preventDefault();
    setError('');
    setNotice('');
    if (newPassword !== confirmPassword) {
      setError('New passwords do not match.');
      return;
    }
    if (newPassword.length < 6) {
      setError('New password must be at least 6 characters.');
      return;
    }
    setPasswordBusy(true);
    try {
      await api.changePassword({
        current_password: currentPassword,
        new_password: newPassword,
      });
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      setNotice('Password changed successfully.');
      await loadPersonalHistory();
    } catch (err) {
      setError(err.message);
    } finally {
      setPasswordBusy(false);
    }
  };

  const isAdmin = String(user?.role || 'operator').toLowerCase() === 'admin';

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      <div className="page-header" style={{ marginBottom: 0 }}>
        <h1 className="page-title">Account</h1>
        <span className={`role-pill${isAdmin ? ' admin' : ''}`}>
          {isAdmin ? 'Administrator' : 'Operator'}
        </span>
      </div>

      {error && (
        <div className="alert alert-error" style={{ marginBottom: 0 }}>
          <AlertTriangle size={18} />
          <span>{error}</span>
        </div>
      )}

      {notice && (
        <div className="alert alert-success" style={{ marginBottom: 0 }}>
          <CheckCircle2 size={18} />
          <span>{notice}</span>
        </div>
      )}

      <div className="grid-3">
        <div className="card">
          <div className="card-title">
            <UserCircle size={18} color="#2563EB" />
            Account Details
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.65rem', fontSize: '0.86rem' }}>
            <div>
              <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>USERNAME</div>
              <div className="mono" style={{ fontWeight: 700 }}>{user?.username}</div>
            </div>
            <div>
              <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>ROLE</div>
              <div style={{ fontWeight: 600, textTransform: 'capitalize' }}>{user?.role || 'operator'}</div>
            </div>
            <div>
              <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>USER ID</div>
              <div className="mono" style={{ fontSize: '0.76rem', color: 'var(--text-secondary)' }}>{user?.id}</div>
            </div>
            <div>
              <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>MEMBER SINCE</div>
              <div className="mono">{user?.created_at ? new Date(user.created_at).toLocaleDateString() : '—'}</div>
            </div>
          </div>
        </div>

        <form className="card" onSubmit={handleSaveProfile}>
          <div className="card-title">
            <User size={18} color="#2563EB" />
            Edit Profile
          </div>
          <div className="form-group">
            <label className="form-label">Full Name</label>
            <input
              type="text"
              className="form-input"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              required
              minLength={2}
            />
          </div>
          <div className="form-group">
            <label className="form-label">Email Address</label>
            <div style={{ position: 'relative' }}>
              <input
                type="email"
                className="form-input"
                style={{ paddingLeft: '2rem' }}
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
              <Mail
                size={14}
                color="#64748B"
                style={{ position: 'absolute', left: '0.65rem', top: '50%', transform: 'translateY(-50%)' }}
              />
            </div>
          </div>
          <button type="submit" className="btn btn-primary" disabled={profileBusy}>
            <Save size={15} /> {profileBusy ? 'Saving...' : 'Save Profile'}
          </button>
        </form>

        <form className="card" onSubmit={handleChangePassword}>
          <div className="card-title">
            <KeyRound size={18} color="#2563EB" />
            Change Password
          </div>
          <div className="form-group">
            <label className="form-label">Current Password</label>
            <input
              type="password"
              className="form-input"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              required
            />
          </div>
          <div className="form-group">
            <label className="form-label">New Password</label>
            <input
              type="password"
              className="form-input"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              required
              minLength={6}
            />
          </div>
          <div className="form-group">
            <label className="form-label">Confirm New Password</label>
            <input
              type="password"
              className="form-input"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              required
              minLength={6}
            />
          </div>
          <button type="submit" className="btn btn-primary" disabled={passwordBusy}>
            <KeyRound size={15} /> {passwordBusy ? 'Updating...' : 'Update Password'}
          </button>
        </form>
      </div>

      <div className="card">
        <div className="card-title">
          <ShieldCheck size={18} color="#2563EB" />
          Personal Activity History
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Timestamp</th>
                <th>Action</th>
                <th>Module</th>
                <th>Description</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {history.length === 0 ? (
                <tr>
                  <td colSpan={5} style={{ textAlign: 'center', color: 'var(--text-muted)' }}>
                    No recent activity recorded for this account.
                  </td>
                </tr>
              ) : (
                history.map((item) => (
                  <tr key={item.id}>
                    <td className="mono" style={{ whiteSpace: 'nowrap', fontSize: '0.78rem' }}>
                      {item.created_at ? new Date(item.created_at).toLocaleString() : '—'}
                    </td>
                    <td className="mono" style={{ fontSize: '0.78rem', fontWeight: 600 }}>
                      {item.action}
                    </td>
                    <td>{item.module}</td>
                    <td>{item.description}</td>
                    <td>
                      <StatusBadge status={item.status === 'Success' ? 'completed' : 'error'} label={item.status} />
                    </td>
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
