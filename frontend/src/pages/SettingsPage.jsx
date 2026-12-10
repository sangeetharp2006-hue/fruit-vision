import React, { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  Camera,
  Cpu,
  Lock,
  Plug,
  PlugZap,
  RefreshCw,
  Save,
  Sliders,
  Video,
} from 'lucide-react';
import { api } from '../services/api';
import { connectManagedWebSocket } from '../services/ws';
import BoundaryControls from '../components/BoundaryControls';
import StatusBadge from '../components/StatusBadge';

const RESOLUTIONS = [
  { label: '640 × 480', width: 640, height: 480 },
  { label: '1280 × 720', width: 1280, height: 720 },
  { label: '1920 × 1080', width: 1920, height: 1080 },
];

export default function SettingsPage({
  cameraStatus,
  refreshCameraStatus,
  liveStats,
  onBoundaryChange,
  onBoundarySave,
}) {
  const [cameras, setCameras] = useState([]);
  const [scanning, setScanning] = useState(false);
  const [cameraType, setCameraType] = useState(cameraStatus?.camera_type || 'usb');
  const [deviceIndex, setDeviceIndex] = useState(cameraStatus?.device_index ?? 0);
  const [rtspUrl, setRtspUrl] = useState('');
  const [resolutionKey, setResolutionKey] = useState('1280x720');
  const [fps, setFps] = useState(30);
  const [previewFrame, setPreviewFrame] = useState(null);
  const [modelInfo, setModelInfo] = useState(null);
  const [confThreshold, setConfThreshold] = useState(0.2);
  const [iouThreshold, setIouThreshold] = useState(0.45);
  const [autoSaveBoundary, setAutoSaveBoundary] = useState(() => {
    try {
      return localStorage.getItem('fruitvision_auto_save_boundary') !== 'false';
    } catch {
      return true;
    }
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const previewWsRef = useRef(null);

  const scanDevices = async () => {
    setScanning(true);
    setError('');
    try {
      const res = await api.detectCameras();
      const list = res.cameras || [];
      setCameras(list);
      if (list.length > 0 && cameraStatus?.device_index == null) {
        setDeviceIndex(list[0].index);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setScanning(false);
    }
  };

  useEffect(() => {
    scanDevices();
    refreshCameraStatus();
    api
      .getProcessingStatus()
      .then((res) => {
        setModelInfo(res.model);
        if (res.model?.conf_threshold != null) setConfThreshold(res.model.conf_threshold);
        if (res.model?.iou_threshold != null) setIouThreshold(res.model.iou_threshold);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!cameraStatus?.connected) {
      if (previewWsRef.current) {
        previewWsRef.current.close();
        previewWsRef.current = null;
      }
      setPreviewFrame(null);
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
  }, [cameraStatus?.connected]);

  const isLocked = Boolean(cameraStatus?.locked_by_session);

  const handleConnect = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    setNotice('');
    const [w, h] = resolutionKey.split('x').map(Number);
    try {
      await api.connectCamera({
        camera_type: cameraType,
        device_index: cameraType === 'usb' ? Number(deviceIndex) : null,
        rtsp_url: cameraType === 'rtsp' ? rtspUrl : null,
        width: w,
        height: h,
        fps: Number(fps),
      });
      await refreshCameraStatus();
      setNotice('Camera connected.');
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
    setNotice('');
    try {
      await api.disconnectCamera(false);
      await refreshCameraStatus();
      setNotice('Camera disconnected.');
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleReconnect = async () => {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await api.reconnectCamera();
      await refreshCameraStatus();
      setNotice('Camera reconnected.');
    } catch (err) {
      setError(err.message);
      await refreshCameraStatus();
    } finally {
      setBusy(false);
    }
  };

  const handleSaveDetectionSettings = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const res = await api.updateDetectionSettings({
        conf_threshold: Number(confThreshold),
        iou_threshold: Number(iouThreshold),
      });
      if (res?.model) setModelInfo(res.model);
      setNotice('Detection thresholds updated and audited.');
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleToggleAutoSave = (checked) => {
    setAutoSaveBoundary(checked);
    try {
      localStorage.setItem('fruitvision_auto_save_boundary', String(checked));
    } catch {
      // ignore storage errors
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      <div className="page-header" style={{ marginBottom: 0 }}>
        <h1 className="page-title">Settings</h1>
        <StatusBadge status={cameraStatus?.status || 'disconnected'} />
      </div>

      {(error || cameraStatus?.error_message) && (
        <div className="alert alert-error" style={{ justifyContent: 'space-between', marginBottom: 0 }}>
          <span style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <AlertTriangle size={18} />
            {error || cameraStatus?.error_message}
          </span>
          {cameraStatus?.can_reconnect && !cameraStatus?.connected && (
            <button className="btn btn-outline" onClick={handleReconnect} disabled={busy}>
              <RefreshCw size={15} /> Reconnect
            </button>
          )}
        </div>
      )}

      {notice && <div className="alert alert-success" style={{ marginBottom: 0 }}>{notice}</div>}

      {isLocked && (
        <div className="alert alert-info" style={{ marginBottom: 0 }}>
          <Lock size={17} />
          <span>Camera locked by active session <strong className="mono">{cameraStatus.locked_by_session}</strong>.</span>
        </div>
      )}

      <div className="monitor-grid">
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.15rem' }}>
          <div className="card">
            <div className="card-title">
              <Video size={18} color="#2563EB" />
              Camera Preview
            </div>
            <div className="video-stage">
              {previewFrame ? (
                <img src={previewFrame} alt="Camera preview" />
              ) : (
                <div className="video-placeholder">
                  <Camera size={38} color="#38BDF8" style={{ marginBottom: '0.5rem', opacity: 0.9 }} />
                  <div style={{ fontWeight: 600, color: '#FFFFFF' }}>No Preview</div>
                </div>
              )}
            </div>
          </div>

          <BoundaryControls
            boundary={liveStats?.boundary}
            onChange={onBoundaryChange}
            onSave={onBoundarySave}
          />
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.15rem' }}>
          <form className="card" onSubmit={handleConnect}>
            <div className="card-title" style={{ justifyContent: 'space-between' }}>
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.5rem' }}>
                <Camera size={18} color="#2563EB" />
                Device Configuration
              </span>
              <button
                type="button"
                className="btn btn-outline"
                style={{ padding: '0.3rem 0.65rem', fontSize: '0.78rem' }}
                onClick={scanDevices}
                disabled={scanning}
              >
                <RefreshCw size={13} /> {scanning ? 'Scanning...' : 'Detect'}
              </button>
            </div>

            <div className="form-group">
              <label className="form-label">Source Type</label>
              <select
                className="form-select"
                value={cameraType}
                onChange={(e) => setCameraType(e.target.value)}
                disabled={isLocked}
              >
                <option value="usb">USB Webcam / Laptop Camera</option>
                <option value="rtsp">IP Camera (RTSP)</option>
              </select>
            </div>

            {cameraType === 'usb' ? (
              <div className="form-group">
                <label className="form-label">Device</label>
                <select
                  className="form-select"
                  value={deviceIndex}
                  onChange={(e) => setDeviceIndex(Number(e.target.value))}
                  disabled={isLocked}
                >
                  {cameras.length > 0 ? (
                    cameras.map((cam) => (
                      <option key={cam.index} value={cam.index}>
                        {cam.name} (#{cam.index})
                      </option>
                    ))
                  ) : (
                    [0, 1, 2, 3].map((idx) => (
                      <option key={idx} value={idx}>
                        Camera #{idx}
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
                  placeholder="rtsp://user:pass@192.168.1.50:554/h264"
                  value={rtspUrl}
                  onChange={(e) => setRtspUrl(e.target.value)}
                  disabled={isLocked}
                  required
                />
              </div>
            )}

            <div className="grid-2" style={{ gap: '0.7rem' }}>
              <div className="form-group">
                <label className="form-label">Resolution</label>
                <select
                  className="form-select"
                  value={resolutionKey}
                  onChange={(e) => setResolutionKey(e.target.value)}
                  disabled={isLocked}
                >
                  {RESOLUTIONS.map((r) => (
                    <option key={r.label} value={`${r.width}x${r.height}`}>
                      {r.label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-group">
                <label className="form-label">Frame Rate</label>
                <select
                  className="form-select"
                  value={fps}
                  onChange={(e) => setFps(Number(e.target.value))}
                  disabled={isLocked}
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
              <button type="submit" className="btn btn-primary" disabled={busy || isLocked}>
                <Plug size={15} /> Connect
              </button>
              <button
                type="button"
                className="btn btn-outline"
                onClick={handleDisconnect}
                disabled={busy || !cameraStatus?.connected || isLocked}
              >
                <PlugZap size={15} /> Disconnect
              </button>
              <button
                type="button"
                className="btn btn-outline"
                onClick={handleReconnect}
                disabled={busy || !cameraStatus?.can_reconnect || isLocked}
              >
                <RefreshCw size={15} /> Reconnect
              </button>
            </div>
          </form>

          <form className="card" onSubmit={handleSaveDetectionSettings}>
            <div className="card-title">
              <Sliders size={18} color="#2563EB" />
              Detection & Segmentation Thresholds
            </div>
            <div className="form-group">
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.25rem' }}>
                <label className="form-label" style={{ marginBottom: 0 }}>Confidence Threshold</label>
                <span className="mono" style={{ fontWeight: 700, color: '#2563EB' }}>{Math.round(confThreshold * 100)}% ({confThreshold})</span>
              </div>
              <input
                type="range"
                min={0.05}
                max={0.95}
                step={0.05}
                value={confThreshold}
                onChange={(e) => setConfThreshold(Number(e.target.value))}
                style={{ width: '100%' }}
              />
            </div>
            <div className="form-group">
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.25rem' }}>
                <label className="form-label" style={{ marginBottom: 0 }}>IoU (NMS) Threshold</label>
                <span className="mono" style={{ fontWeight: 700, color: '#2563EB' }}>{Math.round(iouThreshold * 100)}% ({iouThreshold})</span>
              </div>
              <input
                type="range"
                min={0.10}
                max={0.95}
                step={0.05}
                value={iouThreshold}
                onChange={(e) => setIouThreshold(Number(e.target.value))}
                style={{ width: '100%' }}
              />
            </div>

            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '0.9rem', fontSize: '0.84rem' }}>
              <label style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={autoSaveBoundary}
                  onChange={(e) => handleToggleAutoSave(e.target.checked)}
                />
                Persist boundary layout preferences in browser
              </label>
            </div>

            <button type="submit" className="btn btn-primary" disabled={busy}>
              <Save size={15} /> Save Detection Settings
            </button>
          </form>

          {modelInfo && (
            <div className="card">
              <div className="card-title">
                <Cpu size={18} color="#2563EB" />
                YOLO Model Engine
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.4rem', fontSize: '0.84rem', color: 'var(--text-secondary)' }}>
                <div>Weights: <strong className="mono" style={{ color: 'var(--text-primary)' }}>{modelInfo.model_path}</strong></div>
                <div>Device: <strong className="mono" style={{ color: 'var(--text-primary)' }}>{modelInfo.device?.toUpperCase()}</strong></div>
                <div>Classes: <strong style={{ color: 'var(--text-primary)' }}>{(modelInfo.supported_classes || []).join(', ')}</strong></div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
