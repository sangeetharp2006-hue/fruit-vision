import React, { useState } from 'react';
import { AlertTriangle, Lock, Mail, ScanEye, User, UserPlus, LogIn } from 'lucide-react';
import { api, setStoredToken } from '../services/api';

export default function AuthPage({ onAuthenticated }) {
  const [mode, setMode] = useState('login'); // 'login' | 'register'
  const [fullName, setFullName] = useState('');
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [role, setRole] = useState('operator');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');

    if (mode === 'register') {
      if (password !== confirmPassword) {
        setError('Passwords do not match.');
        return;
      }
      if (password.length < 6) {
        setError('Password must be at least 6 characters.');
        return;
      }
    }

    setBusy(true);
    try {
      const res =
        mode === 'login'
          ? await api.login({ identifier, password })
          : await api.register({
              full_name: fullName,
              username,
              email,
              password,
              role,
            });
      setStoredToken(res.access_token);
      if (onAuthenticated) {
        onAuthenticated(res.user);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      style={{
        minHeight: '100vh',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: '1.5rem',
        background: 'linear-gradient(135deg, #0D1F66 0%, #16308D 55%, #1E40AF 100%)',
        position: 'relative',
        overflow: 'hidden',
      }}
    >
      <div
        style={{
          position: 'absolute',
          top: '-14%',
          right: '-8%',
          width: 420,
          height: 420,
          borderRadius: '999px',
          background: 'radial-gradient(circle, rgba(56, 189, 248, 0.22), transparent 68%)',
          pointerEvents: 'none',
        }}
      />
      <div
        style={{
          position: 'absolute',
          bottom: '-16%',
          left: '-6%',
          width: 380,
          height: 380,
          borderRadius: '999px',
          background: 'radial-gradient(circle, rgba(251, 191, 36, 0.14), transparent 70%)',
          pointerEvents: 'none',
        }}
      />
      <div
        className="card"
        style={{
          width: '100%',
          maxWidth: 430,
          padding: '2rem',
          background: '#FFFFFF',
          border: '1px solid rgba(255, 255, 255, 0.2)',
          boxShadow: '0 25px 60px -15px rgba(7, 17, 56, 0.55)',
          position: 'relative',
          zIndex: 1,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.8rem', marginBottom: '1.5rem' }}>
          <div className="brand-icon" style={{ width: 44, height: 44 }}>
            <ScanEye size={24} />
          </div>
          <div>
            <div style={{ fontSize: '1.25rem', fontWeight: 800, color: '#0D1F66' }}>
              FruitVision
            </div>
            <div style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', fontWeight: 500 }}>
              Detection &amp; Counting
            </div>
          </div>
        </div>

        <div className="segmented-control" style={{ width: '100%', marginBottom: '1.25rem' }}>
          <button
            type="button"
            className={`segmented-btn${mode === 'login' ? ' active' : ''}`}
            style={{ flex: 1, padding: '0.5rem' }}
            onClick={() => {
              setMode('login');
              setError('');
            }}
          >
            Login
          </button>
          <button
            type="button"
            className={`segmented-btn${mode === 'register' ? ' active' : ''}`}
            style={{ flex: 1, padding: '0.5rem' }}
            onClick={() => {
              setMode('register');
              setError('');
            }}
          >
            Register
          </button>
        </div>

        {error && (
          <div className="alert alert-error" style={{ marginBottom: '1rem' }}>
            <AlertTriangle size={17} />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit}>
          {mode === 'login' ? (
            <>
              <div className="form-group">
                <label className="form-label">Email or Username</label>
                <div style={{ position: 'relative' }}>
                  <input
                    type="text"
                    className="form-input"
                    style={{ paddingLeft: '2.2rem' }}
                    placeholder="operator@fruitvision.ai"
                    value={identifier}
                    onChange={(e) => setIdentifier(e.target.value)}
                    required
                  />
                  <User
                    size={16}
                    color="#64748B"
                    style={{ position: 'absolute', left: '0.7rem', top: '50%', transform: 'translateY(-50%)' }}
                  />
                </div>
              </div>

              <div className="form-group">
                <label className="form-label">Password</label>
                <div style={{ position: 'relative' }}>
                  <input
                    type="password"
                    className="form-input"
                    style={{ paddingLeft: '2.2rem' }}
                    placeholder="Enter password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    required
                  />
                  <Lock
                    size={16}
                    color="#64748B"
                    style={{ position: 'absolute', left: '0.7rem', top: '50%', transform: 'translateY(-50%)' }}
                  />
                </div>
              </div>
            </>
          ) : (
            <>
              <div className="form-group">
                <label className="form-label">Full Name</label>
                <input
                  type="text"
                  className="form-input"
                  placeholder="Alex Mercer"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  required
                  minLength={2}
                />
              </div>

              <div className="grid-2" style={{ gap: '0.75rem' }}>
                <div className="form-group">
                  <label className="form-label">Username</label>
                  <input
                    type="text"
                    className="form-input"
                    placeholder="alex_op"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    required
                    minLength={3}
                  />
                </div>
                <div className="form-group">
                  <label className="form-label">Email</label>
                  <div style={{ position: 'relative' }}>
                    <input
                      type="email"
                      className="form-input"
                      style={{ paddingLeft: '2rem' }}
                      placeholder="alex@company.com"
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
              </div>

              <div className="grid-2" style={{ gap: '0.75rem' }}>
                <div className="form-group">
                  <label className="form-label">Password</label>
                  <input
                    type="password"
                    className="form-input"
                    placeholder="Min 6 chars"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    required
                    minLength={6}
                  />
                </div>
                <div className="form-group">
                  <label className="form-label">Confirm Password</label>
                  <input
                    type="password"
                    className="form-input"
                    placeholder="Repeat password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    required
                    minLength={6}
                  />
                </div>
              </div>

              <div className="form-group">
                <label className="form-label">Account Role</label>
                <select
                  className="form-select"
                  value={role}
                  onChange={(e) => setRole(e.target.value)}
                >
                  <option value="operator">Operator (Standard Account History)</option>
                  <option value="admin">Administrator (Full Fleet & Audit Access)</option>
                </select>
              </div>
            </>
          )}

          <button
            type="submit"
            className="btn btn-primary"
            style={{ width: '100%', padding: '0.72rem', marginTop: '0.35rem' }}
            disabled={busy}
          >
            {mode === 'login' ? (
              <>
                <LogIn size={16} /> {busy ? 'Signing in...' : 'Sign In'}
              </>
            ) : (
              <>
                <UserPlus size={16} /> {busy ? 'Creating Account...' : 'Create Account'}
              </>
            )}
          </button>
        </form>
      </div>
    </div>
  );
}
