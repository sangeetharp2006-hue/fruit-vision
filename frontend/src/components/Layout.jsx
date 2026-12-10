import React, { useEffect, useState } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import {
  Activity,
  BarChart3,
  Camera,
  ChevronLeft,
  ChevronRight,
  Clock,
  FileVideo,
  Image as ImageIcon,
  LayoutDashboard,
  LogOut,
  Menu,
  ScanEye,
  Server,
  Settings2,
  ShieldCheck,
  User,
  UserCircle,
  X,
} from 'lucide-react';
import StatusBadge from './StatusBadge';

const PRIMARY_NAV = [
  { to: '/', label: 'Dashboard Overview', icon: LayoutDashboard, end: true },
  { to: '/live', label: 'Live Camera', icon: Camera },
  { to: '/video', label: 'Video Processing', icon: FileVideo },
  { to: '/photo', label: 'Photo Processing', icon: ImageIcon },
  { to: '/counting', label: 'Real-Time Counting', icon: Activity },
  { to: '/reports', label: 'Reports', icon: BarChart3 },
  { to: '/audit-logs', label: 'Audit Logs', icon: ShieldCheck },
];

const SYSTEM_NAV = [
  { to: '/account', label: 'Account / Profile', icon: UserCircle },
  { to: '/settings', label: 'Settings', icon: Settings2 },
];

const PAGE_TITLES = {
  '/': 'Dashboard Overview',
  '/live': 'Live Camera Monitoring',
  '/video': 'Video Processing',
  '/upload': 'Video Processing',
  '/photo': 'Photo Processing',
  '/counting': 'Real-Time Counting & Boundary Control',
  '/reports': 'Production Analytics & Reports',
  '/audit-logs': 'Audit Logs & Activity History',
  '/account': 'Account & Profile',
  '/settings': 'System & Detection Settings',
};

export default function Layout({ children, liveStats, cameraStatus, backendOnline, user, onLogout }) {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [now, setNow] = useState(() => new Date());
  const location = useLocation();

  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(t);
  }, []);

  const formattedDateTime = now.toLocaleString(undefined, {
    month: 'short',
    day: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });

  const activeTitle = PAGE_TITLES[location.pathname] || 'FruitVision Industrial Analytics';
  const isAdmin = String(user?.role || 'operator').toLowerCase() === 'admin';

  return (
    <div className={`app-shell${sidebarCollapsed ? ' sidebar-collapsed' : ''}`}>
      <div
        className={`sidebar-backdrop${sidebarOpen ? ' open' : ''}`}
        onClick={() => setSidebarOpen(false)}
      />

      <aside className={`sidebar${sidebarOpen ? ' open' : ''}${sidebarCollapsed ? ' collapsed' : ''}`}>
        <div className="brand">
          <div className="brand-icon" title="FruitVision Industrial AI">
            <ScanEye size={20} />
          </div>
          <div className="brand-text" style={{ flex: 1, minWidth: 0 }}>
            <div className="brand-title">FruitVision</div>
            <div className="brand-sub">Analytics Suite</div>
          </div>
          <button
            type="button"
            className="collapse-btn"
            onClick={() => setSidebarCollapsed((c) => !c)}
            aria-label={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            title={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {sidebarCollapsed ? <ChevronRight size={15} /> : <ChevronLeft size={15} />}
          </button>
          <button
            type="button"
            className="menu-toggle"
            style={{ border: 'none', background: 'transparent' }}
            onClick={() => setSidebarOpen(false)}
            aria-label="Close sidebar"
          >
            <X size={18} />
          </button>
        </div>

        <nav className="nav-links" aria-label="Primary modules">
          <div className="nav-section-label">Operations</div>
          {PRIMARY_NAV.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              title={label}
              onClick={() => setSidebarOpen(false)}
              className={({ isActive }) => `nav-item${isActive ? ' active' : ''}`}
            >
              <Icon size={18} style={{ flexShrink: 0 }} />
              <span className="nav-label">{label}</span>
            </NavLink>
          ))}

          <div className="nav-section-label" style={{ marginTop: '0.5rem' }}>
            Administration
          </div>
          {SYSTEM_NAV.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              title={label}
              onClick={() => setSidebarOpen(false)}
              className={({ isActive }) => `nav-item${isActive ? ' active' : ''}`}
            >
              <Icon size={18} style={{ flexShrink: 0 }} />
              <span className="nav-label">{label}</span>
            </NavLink>
          ))}

          {onLogout && (
            <button
              type="button"
              title="Logout"
              onClick={() => {
                setSidebarOpen(false);
                onLogout();
              }}
              className="nav-item nav-logout-btn"
            >
              <LogOut size={18} style={{ flexShrink: 0 }} />
              <span className="nav-label">Logout</span>
            </button>
          )}
        </nav>

        <div className="sidebar-footer">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span>Pipeline</span>
            <StatusBadge status={liveStats?.status || 'idle'} />
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span>Source</span>
            <span style={{ fontWeight: 600, color: '#FFFFFF', fontSize: '0.76rem' }}>
              {liveStats?.input_source_label || 'None'}
            </span>
          </div>
        </div>
      </aside>

      <div className="content-wrapper">
        <header className="topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="menu-toggle"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open menu"
            >
              <Menu size={18} />
            </button>
            <span className="topbar-title">{activeTitle}</span>
          </div>

          <div className="topbar-right">
            <span className="topbar-clock mono">
              <Clock size={14} color="#2563EB" />
              {formattedDateTime}
            </span>

            <span
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '0.35rem',
                fontSize: '0.78rem',
                color: 'var(--text-secondary)',
              }}
            >
              <Camera size={14} color="#2563EB" />
              <StatusBadge
                status={cameraStatus?.status || 'disconnected'}
                label={cameraStatus?.connected ? 'Camera Online' : 'Camera Offline'}
              />
            </span>

            <span
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '0.35rem',
                fontSize: '0.78rem',
                color: 'var(--text-secondary)',
              }}
            >
              <Server size={14} color="#16A34A" />
              <StatusBadge
                status={backendOnline ? 'online' : 'offline'}
                label={backendOnline ? 'System Healthy' : 'Backend Offline'}
              />
            </span>

            <NavLink to="/account" className="profile-pill" style={{ textDecoration: 'none' }} title={user?.email || 'Account'}>
              <div className="profile-avatar">
                <User size={14} />
              </div>
              <span>{user?.full_name || user?.username || 'Operator'}</span>
              <span className={`role-pill${isAdmin ? ' admin' : ''}`}>{isAdmin ? 'Admin' : 'Operator'}</span>
            </NavLink>
          </div>
        </header>

        <main className="main-content module-fade">{children}</main>
      </div>
    </div>
  );
}
