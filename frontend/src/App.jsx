import React, { useCallback, useEffect, useRef, useState } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { api, getStoredToken, setStoredToken } from './services/api';
import { connectManagedWebSocket } from './services/ws';
import Layout from './components/Layout';
import AuthPage from './pages/AuthPage';
import OverviewPage from './pages/OverviewPage';
import LiveCameraPage from './pages/LiveCameraPage';
import VideoUploadPage from './pages/VideoUploadPage';
import PhotoDetectPage from './pages/PhotoDetectPage';
import RealTimeCountingPage from './pages/RealTimeCountingPage';
import ReportsPage from './pages/ReportsPage';
import AuditLogsPage from './pages/AuditLogsPage';
import AccountPage from './pages/AccountPage';
import SettingsPage from './pages/SettingsPage';

const SAVED_BOUNDARY_KEY = 'fruitvision_boundary_v1';

export default function App() {
  const [user, setUser] = useState(null);
  const [authChecking, setAuthChecking] = useState(true);
  const [liveStats, setLiveStats] = useState(null);
  const [liveFrame, setLiveFrame] = useState(null);
  const [cameraStatus, setCameraStatus] = useState(null);
  const [backendOnline, setBackendOnline] = useState(true);
  const streamWsRef = useRef(null);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setAuthChecking(false);
      return;
    }
    api
      .getMe()
      .then((res) => {
        setUser(res.user);
      })
      .catch(() => {
        setStoredToken('');
        setUser(null);
      })
      .finally(() => {
        setAuthChecking(false);
      });
  }, []);

  const refreshCameraStatus = useCallback(async () => {
    try {
      const health = await api.getHealth();
      setBackendOnline(true);
      if (health?.camera) {
        setCameraStatus(health.camera);
      }
    } catch {
      setBackendOnline(false);
    }
  }, []);

  useEffect(() => {
    if (!user) return undefined;

    api
      .getDashboardStats()
      .then((stats) => {
        setBackendOnline(true);
        try {
          const savedRaw = localStorage.getItem(SAVED_BOUNDARY_KEY);
          if (savedRaw && stats?.status === 'idle') {
            const saved = JSON.parse(savedRaw);
            api.updateBoundary(saved).catch(() => {});
            stats.boundary = saved;
          }
        } catch {
          // ignore localStorage errors
        }
        setLiveStats(stats);
      })
      .catch(() => setBackendOnline(false));

    refreshCameraStatus();

    const conn = connectManagedWebSocket('/ws/stream', {
      onOpen: () => setBackendOnline(true),
      onMessage: (msg) => {
        if (msg.type === 'frame_update') {
          if (msg.frame) {
            setLiveFrame(`data:image/jpeg;base64,${msg.frame}`);
          }
          if (msg.stats) {
            setLiveStats(msg.stats);
          } else if (msg.quick) {
            setLiveStats((prev) => (prev ? { ...prev, ...msg.quick } : msg.quick));
          }
        } else if (msg.type === 'stats' && msg.stats) {
          setLiveStats(msg.stats);
          if (msg.stats.status === 'idle') {
            setLiveFrame(null);
          }
        }
      },
    });
    streamWsRef.current = conn;

    const timer = setInterval(refreshCameraStatus, 5000);
    return () => {
      clearInterval(timer);
      conn.close();
    };
  }, [user, refreshCameraStatus]);

  const handleBoundaryChange = useCallback(async (boundary) => {
    setLiveStats((prev) => (prev ? { ...prev, boundary } : prev));
    if (streamWsRef.current) {
      streamWsRef.current.send({ action: 'update_boundary', ...boundary });
    }
    try {
      await api.updateBoundary(boundary);
    } catch {
      // ignore transient error
    }
  }, []);

  const handleBoundarySave = useCallback(async (boundary) => {
    try {
      localStorage.setItem(SAVED_BOUNDARY_KEY, JSON.stringify(boundary));
    } catch {
      // ignore storage quota errors
    }
    await api.updateBoundary(boundary);
  }, []);

  const handlePhotoResult = useCallback((frameB64, stats) => {
    if (frameB64) {
      setLiveFrame(`data:image/jpeg;base64,${frameB64}`);
    }
    if (stats) {
      setLiveStats(stats);
    }
  }, []);

  const handleLogout = useCallback(async () => {
    try {
      await api.logout();
    } catch {
      // ignore network failure during logout
    }
    setStoredToken('');
    setUser(null);
    if (streamWsRef.current) {
      streamWsRef.current.close();
      streamWsRef.current = null;
    }
  }, []);

  if (authChecking) {
    return (
      <div
        style={{
          minHeight: '100vh',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          color: 'var(--text-secondary)',
          background: 'var(--bg-primary)',
          fontWeight: 600,
        }}
      >
        Loading FruitVision...
      </div>
    );
  }

  if (!user) {
    return <AuthPage onAuthenticated={setUser} />;
  }

  return (
    <BrowserRouter>
      <Layout
        liveStats={liveStats}
        cameraStatus={cameraStatus}
        backendOnline={backendOnline}
        user={user}
        onLogout={handleLogout}
      >
        <Routes>
          <Route
            path="/"
            element={
              <OverviewPage
                liveStats={liveStats}
                liveFrame={liveFrame}
                cameraStatus={cameraStatus}
              />
            }
          />
          <Route
            path="/live"
            element={
              <LiveCameraPage
                cameraStatus={cameraStatus}
                refreshCameraStatus={refreshCameraStatus}
                liveStats={liveStats}
                liveFrame={liveFrame}
                onBoundaryChange={handleBoundaryChange}
                onBoundarySave={handleBoundarySave}
              />
            }
          />
          <Route
            path="/video"
            element={
              <VideoUploadPage
                liveStats={liveStats}
                liveFrame={liveFrame}
                onBoundaryChange={handleBoundaryChange}
                onBoundarySave={handleBoundarySave}
              />
            }
          />
          <Route path="/upload" element={<Navigate to="/video" replace />} />
          <Route
            path="/photo"
            element={
              <PhotoDetectPage
                liveStats={liveStats}
                liveFrame={liveFrame}
                onBoundaryChange={handleBoundaryChange}
                onBoundarySave={handleBoundarySave}
                onPhotoResult={handlePhotoResult}
              />
            }
          />
          <Route
            path="/counting"
            element={
              <RealTimeCountingPage
                liveStats={liveStats}
                liveFrame={liveFrame}
                onBoundaryChange={handleBoundaryChange}
                onBoundarySave={handleBoundarySave}
              />
            }
          />
          <Route path="/reports" element={<ReportsPage />} />
          <Route path="/audit-logs" element={<AuditLogsPage user={user} />} />
          <Route path="/account" element={<AccountPage user={user} onUserUpdated={setUser} />} />
          <Route
            path="/settings"
            element={
              <SettingsPage
                cameraStatus={cameraStatus}
                refreshCameraStatus={refreshCameraStatus}
                liveStats={liveStats}
                onBoundaryChange={handleBoundaryChange}
                onBoundarySave={handleBoundarySave}
              />
            }
          />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Layout>
    </BrowserRouter>
  );
}
