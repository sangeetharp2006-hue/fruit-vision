import React, { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  Camera,
  Pause,
  Play,
  Plug,
  PlugZap,
  RefreshCw,
  RotateCcw,
  Square,
} from 'lucide-react';
import { api } from '../services/api';
import { connectManagedWebSocket } from '../services/ws';
import BoundaryControls from '../components/BoundaryControls';
import ProcessingCanvas from '../components/ProcessingCanvas';
import ModuleDashboard from '../components/ModuleDashboard';
import StatusBadge from '../components/StatusBadge';

const RESOLUTIONS = [
  { label: '640×480', width: 640, height: 480 },
  { label: '1280×720', width: 1280, height: 720 },
  { label: '1920×1080', width: 1920, height: 1080 },
];

export default function LiveCameraPage({
  cameraStatus,
  refreshCameraStatus,
  liveStats,
  liveFrame,
  onBoundaryChange,
  onBoundarySave,
}) {
  const [cameras, setCameras] = useState([]);
  const [scanning, setScanning] = useState(false);
  const [cameraType, setCameraType] = useState(cameraStatus?.camera_type || 'usb');
  const [selectedIndex, setSelectedIndex] = useState(cameraStatus?.device_index ?? 0);
  const [rtspUrl, setRtspUrl] = useState('');
  const [resolutionKey, setResolutionKey] = useState('1280x720');
  const [targetFps, setTargetFps] = useState(30);
  const [previewFrame, setPreviewFrame] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const previewWsRef = useRef(null);

  const scanCameras = async () => {
    setScanning(true);
    setError('');
    try {
      const res = await api.detectCameras();
      const list = res.cameras || [];
      setCameras(list);
      if (list.length > 0 && cameraStatus?.device_index == null) {
        setSelectedIndex(list[0].index);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setScanning(false);
    }
  };

  useEffect(() => {
    scanCameras();
    refreshCameraStatus();
  }, []);

  const procStatus = liveStats?.status || 'idle';
  const isActiveSession = procStatus === 'running' || procStatus === 'paused';
  const activeIsCamera = liveStats?.input_source === 'camera';
  const cameraBusyProcessing = activeIsCamera && isActiveSession;

  useEffect(() => {
    if (!cameraStatus?.connected || cameraBusyProcessing) {
      if (previewWsRef.current) {
        previewWsRef.current.close();
        previewWsRef.current = null;
      }
      if (!cameraStatus?.connected) setPreviewFrame(null);
      return;
    }

    const conn = connectManagedWebSocket('/ws/camera/preview', {
      onMessage: (msg) => {
        if (msg.type === 'preview_frame' && msg.frame) {
          setPreviewFrame(`data:image/jpeg;base64,${msg.frame}`);
        }
      },
    });
    previewWsRef.current = conn;
    return () => {
      conn.close();
      previewWsRef.current = null;
    };
  }, [cameraStatus?.connected, cameraBusyProcessing]);

  const handleConnect = async () => {
    setBusy(true);
    setError('');
    const [w, h] = resolutionKey.split('x').map(Number);
    try {
      await api.connectCamera({
        camera_type: cameraType,
        device_index: cameraType === 'usb' ? Number(selectedIndex) : null,
        rtsp_url: cameraType === 'rtsp' ? rtspUrl : null,
        width: w,
        height: h,
        fps: Number(targetFps),
      });
      await refreshCameraStatus();
    } catch (err) {
      setError(err.message);
      await refreshCameraStatus();
    } finally {
      setBusy(false);
    }
  };

  const handleDisconnect = async () => {
    setBusy(true);
    setError('');
    try {
      await api.disconnectCamera(false);
      setPreviewFrame(null);
      await refreshCameraStatus();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleReconnect = async () => {
    setBusy(true);
    setError('');
    try {
      await api.reconnectCamera();
      await refreshCameraStatus();
    } catch (err) {
      setError(err.message);
      await refreshCameraStatus();
    } finally {
      setBusy(false);
    }
  };

  const handleStart = async () => {
    setBusy(true);
    setError('');
    try {
      await api.startProcessing({ source_type: 'camera', boundary: liveStats?.boundary });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const displayedFrame = activeIsCamera && liveFrame ? liveFrame : previewFrame;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      <div className="page-header" style={{ marginBottom: 0 }}>
        <h1 className="page-title">Live Camera</h1>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
          <StatusBadge status={cameraStatus?.status || 'disconnected'} />
          {cameraStatus?.label && (
            <span className="mono" style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
              {cameraStatus.label}
            </span>
          )}
        </div>
      </div>

      {(error || cameraStatus?.error_message || (activeIsCamera && liveStats?.error_message)) && (
        <div className="alert alert-error" style={{ justifyContent: 'space-between', marginBottom: 0 }}>
          <span style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <AlertTriangle size={18} />
            {error || cameraStatus?.error_message || liveStats?.error_message}
          </span>
          {cameraStatus?.can_reconnect && !cameraStatus?.connected && (
            <button className="btn btn-outline" onClick={handleReconnect} disabled={busy}>
              <RefreshCw size={15} /> Reconnect
            </button>
          )}
        </div>
      )}

      <div className="monitor-grid">
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.15rem' }}>
          <ProcessingCanvas
            frameSrc={displayedFrame}
            boundary={liveStats?.boundary}
            showPreviewOverlay={Boolean(previewFrame) && !cameraBusyProcessing}
            status={activeIsCamera ? procStatus : cameraStatus?.connected ? 'connected' : 'idle'}
            fps={activeIsCamera ? liveStats?.fps : cameraStatus?.fps || 0}
            processingTimeSec={activeIsCamera ? liveStats?.processing_time_sec : 0}
            progressPct={0}
            inputSourceLabel={activeIsCamera ? 'Live Camera' : cameraStatus?.connected ? 'Camera Preview' : 'Offline'}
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
                <Camera size={18} color="#2563EB" />
                Camera Source
              </span>
              {cameraType === 'usb' && (
                <button
                  type="button"
                  className="btn btn-outline"
                  style={{ padding: '0.3rem 0.6rem', fontSize: '0.76rem' }}
                  onClick={scanCameras}
                  disabled={scanning || cameraBusyProcessing}
                >
                  <RefreshCw size={13} /> {scanning ? 'Scanning...' : 'Scan'}
                </button>
              )}
            </div>

            <div className="segmented-control" style={{ marginBottom: '0.85rem' }}>
              <button
                type="button"
                className={`segmented-btn${cameraType === 'usb' ? ' active' : ''}`}
                onClick={() => setCameraType('usb')}
                disabled={cameraBusyProcessing}
              >
                USB Webcam
              </button>
              <button
                type="button"
                className={`segmented-btn${cameraType === 'rtsp' ? ' active' : ''}`}
                onClick={() => setCameraType('rtsp')}
                disabled={cameraBusyProcessing}
              >
                IP Camera (RTSP)
              </button>
            </div>

            {cameraType === 'usb' ? (
              <div className="form-group">
                <label className="form-label">Device</label>
                <select
                  className="form-select"
                  value={selectedIndex}
                  onChange={(e) => setSelectedIndex(Number(e.target.value))}
                  disabled={cameraBusyProcessing}
                >
                  {cameras.length === 0 ? (
                    <option value={0}>Default Camera #0</option>
                  ) : (
                    cameras.map((cam) => (
                      <option key={cam.index} value={cam.index}>
                        {cam.name} ({cam.width}×{cam.height})
                      </option>
                    ))
                  )}
                </select>
              </div>
            ) : (
              <div className="form-group">
                <label className="form-label">RTSP URL</label>
                <input
                  type="password"
                  className="form-input mono"
                  placeholder="rtsp://user:pass@192.168.1.50:554/stream1"
                  value={rtspUrl}
                  onChange={(e) => setRtspUrl(e.target.value)}
                  disabled={cameraBusyProcessing}
                />
              </div>
            )}

            <div className="grid-2" style={{ gap: '0.65rem', marginBottom: '0.8rem' }}>
              <div className="form-group" style={{ marginBottom: 0 }}>
                <label className="form-label">Resolution</label>
                <select
                  className="form-select"
                  value={resolutionKey}
                  onChange={(e) => setResolutionKey(e.target.value)}
                  disabled={cameraBusyProcessing}
                >
                  {RESOLUTIONS.map((r) => (
                    <option key={r.label} value={`${r.width}x${r.height}`}>
                      {r.label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-group" style={{ marginBottom: 0 }}>
                <label className="form-label">FPS</label>
                <select
                  className="form-select"
                  value={targetFps}
                  onChange={(e) => setTargetFps(Number(e.target.value))}
                  disabled={cameraBusyProcessing}
                >
                  {[15, 24, 30, 60].map((f) => (
                    <option key={f} value={f}>
                      {f} FPS
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="btn-group">
              <button
                type="button"
                className="btn btn-outline"
                onClick={handleConnect}
                disabled={busy || cameraBusyProcessing}
              >
                <Plug size={15} /> Connect Camera
              </button>
              {cameraStatus?.connected && (
                <button
                  type="button"
                  className="btn btn-outline"
                  onClick={handleDisconnect}
                  disabled={busy || cameraBusyProcessing}
                >
                  <PlugZap size={15} /> Disconnect
                </button>
              )}
              {cameraStatus?.can_reconnect && !cameraStatus?.connected && (
                <button type="button" className="btn btn-outline" onClick={handleReconnect} disabled={busy}>
                  <RefreshCw size={15} /> Reconnect
                </button>
              )}
            </div>
          </div>

          <div className="card">
            <div className="card-title">Detection Session Controls</div>
            <div className="grid-2" style={{ gap: '0.65rem', marginBottom: '0.85rem' }}>
              <div style={{ padding: '0.55rem 0.7rem', background: 'var(--bg-primary)', borderRadius: 'var(--radius-sm)' }}>
                <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>LIVE STREAM FPS</div>
                <div className="mono" style={{ fontWeight: 700, fontSize: '1.05rem', color: '#2563EB' }}>
                  {activeIsCamera ? liveStats?.fps || 0 : cameraStatus?.fps || 0} FPS
                </div>
              </div>
              <div style={{ padding: '0.55rem 0.7rem', background: 'var(--bg-primary)', borderRadius: 'var(--radius-sm)' }}>
                <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>AVG CONFIDENCE</div>
                <div className="mono" style={{ fontWeight: 700, fontSize: '1.05rem', color: '#16A34A' }}>
                  {activeIsCamera && (liveStats?.active_tracks || []).length > 0
                    ? `${Math.round(
                        ((liveStats.active_tracks.reduce((acc, t) => acc + (t.confidence || 0), 0) /
                          liveStats.active_tracks.length) *
                          100)
                      )}%`
                    : '—'}
                </div>
              </div>
            </div>
            <div className="btn-group">
              <button
                type="button"
                className="btn btn-primary"
                onClick={handleStart}
                disabled={!cameraStatus?.connected || isActiveSession || busy}
              >
                <Play size={15} /> Start Detection
              </button>
              {cameraBusyProcessing && procStatus === 'running' && (
                <button type="button" className="btn btn-warning" onClick={() => api.pauseProcessing()}>
                  <Pause size={15} /> Pause
                </button>
              )}
              {cameraBusyProcessing && procStatus === 'paused' && (
                <button type="button" className="btn btn-success" onClick={() => api.resumeProcessing()}>
                  <Play size={15} /> Resume
                </button>
              )}
              {cameraBusyProcessing && (
                <button type="button" className="btn btn-danger" onClick={() => api.stopProcessing()}>
                  <Square size={15} /> Stop
                </button>
              )}
              <button
                type="button"
                className="btn btn-outline"
                onClick={() => api.resetProcessing()}
                disabled={isActiveSession}
              >
                <RotateCcw size={15} /> Reset
              </button>
            </div>
          </div>
        </div>
      </div>

      <ModuleDashboard sourceType="camera" liveStats={liveStats} title="Live Camera Fruit Counts" />
    </div>
  );
}
