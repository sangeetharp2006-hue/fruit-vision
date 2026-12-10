import React, { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  Download,
  FileSpreadsheet,
  FileVideo,
  Pause,
  Play,
  RotateCcw,
  Square,
  UploadCloud,
} from 'lucide-react';
import { api } from '../services/api';
import BoundaryControls from '../components/BoundaryControls';
import ProcessingCanvas from '../components/ProcessingCanvas';
import ModuleDashboard from '../components/ModuleDashboard';

export default function VideoUploadPage({
  liveStats,
  liveFrame,
  onBoundaryChange,
  onBoundarySave,
}) {
  const [selectedVideo, setSelectedVideo] = useState(null);
  const [uploadedVideos, setUploadedVideos] = useState([]);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploading, setUploading] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const fileInputRef = useRef(null);

  const loadVideos = async () => {
    try {
      const res = await api.listVideos();
      const list = res.videos || [];
      setUploadedVideos(list);
      if (!selectedVideo && list.length > 0) {
        setSelectedVideo(list[0]);
      }
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadVideos();
  }, []);

  const handleFileSelected = async (file) => {
    if (!file) return;
    const ext = file.name.split('.').pop()?.toLowerCase();
    if (!['mp4', 'avi', 'mov'].includes(ext)) {
      setError('Unsupported format. Upload MP4, AVI, or MOV.');
      return;
    }
    setError('');
    setUploading(true);
    setUploadProgress(0);
    try {
      const meta = await api.uploadVideo(file, setUploadProgress);
      setSelectedVideo(meta);
      await loadVideos();
    } catch (err) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  };

  const handleStart = async () => {
    if (!selectedVideo) return;
    setBusy(true);
    setError('');
    try {
      await api.startProcessing({
        source_type: 'video',
        video_id: selectedVideo.video_id,
        boundary: liveStats?.boundary,
      });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const procStatus = liveStats?.status || 'idle';
  const isActiveSession = procStatus === 'running' || procStatus === 'paused';
  const activeIsVideo = liveStats?.input_source === 'video';
  const videoBusyProcessing = activeIsVideo && isActiveSession;
  const showProcessed = Boolean(liveFrame) && activeIsVideo;
  const canDownloadProcessed =
    activeIsVideo &&
    liveStats?.session_id &&
    (procStatus === 'completed' || procStatus === 'stopped') &&
    liveStats?.has_processed_media !== false;

  const triggerDownload = (url, filename) => {
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      <div className="page-header" style={{ marginBottom: 0 }}>
        <h1 className="page-title">Video Processing</h1>
        <span className="badge badge-info">MP4 · AVI · MOV</span>
      </div>

      {(error || (activeIsVideo && liveStats?.error_message)) && (
        <div className="alert alert-error" style={{ marginBottom: 0 }}>
          <AlertTriangle size={18} />
          <span>{error || liveStats?.error_message}</span>
        </div>
      )}

      <div className="monitor-grid">
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.15rem' }}>
          <ProcessingCanvas
            frameSrc={
              showProcessed
                ? liveFrame
                : selectedVideo
                ? `/api/videos/${selectedVideo.video_id}/preview`
                : null
            }
            boundary={liveStats?.boundary}
            showPreviewOverlay={!showProcessed && Boolean(selectedVideo)}
            status={activeIsVideo ? procStatus : 'idle'}
            fps={activeIsVideo ? liveStats?.fps : 0}
            processingTimeSec={activeIsVideo ? liveStats?.processing_time_sec : 0}
            progressPct={activeIsVideo ? liveStats?.progress_pct : 0}
            inputSourceLabel={
              activeIsVideo
                ? liveStats?.source_detail
                : selectedVideo
                ? selectedVideo.filename
                : 'No Video'
            }
          />

          {selectedVideo && !videoBusyProcessing && (
            <div className="card">
              <div className="card-title" style={{ justifyContent: 'space-between' }}>
                <span>Source Video Preview</span>
                <span className="mono" style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                  {selectedVideo.filename}
                </span>
              </div>
              <video
                key={selectedVideo.video_id}
                src={`/api/videos/${encodeURIComponent(selectedVideo.video_id)}/file`}
                controls
                style={{ width: '100%', maxHeight: 240, borderRadius: 'var(--radius-sm)', background: '#0F172A' }}
              />
            </div>
          )}

          <BoundaryControls
            boundary={liveStats?.boundary}
            onChange={onBoundaryChange}
            onSave={onBoundarySave}
          />
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.15rem' }}>
          <div className="card">
            <div className="card-title">
              <FileVideo size={18} color="#2563EB" />
              Upload Video
            </div>

            <div
              className={`dropzone${dragging ? ' dragging' : ''}`}
              onClick={() => !videoBusyProcessing && fileInputRef.current?.click()}
              onDragOver={(e) => {
                e.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragging(false);
                if (!videoBusyProcessing) handleFileSelected(e.dataTransfer.files?.[0]);
              }}
            >
              <UploadCloud size={26} color="#2563EB" style={{ marginBottom: '0.35rem' }} />
              <div style={{ fontWeight: 600, fontSize: '0.9rem' }}>
                Drop video or <span style={{ color: '#2563EB', textDecoration: 'underline' }}>Browse</span>
              </div>
              <input
                ref={fileInputRef}
                type="file"
                accept=".mp4,.avi,.mov"
                style={{ display: 'none' }}
                onChange={(e) => handleFileSelected(e.target.files?.[0])}
              />
            </div>

            {uploading && (
              <div style={{ marginTop: '0.65rem' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.78rem', marginBottom: '0.25rem' }}>
                  <span>Uploading...</span>
                  <span className="mono">{uploadProgress}%</span>
                </div>
                <div style={{ height: 7, background: '#E2E8F0', borderRadius: 999, overflow: 'hidden' }}>
                  <div style={{ width: `${uploadProgress}%`, height: '100%', background: 'linear-gradient(90deg, #2563EB, #38BDF8)' }} />
                </div>
              </div>
            )}

            {selectedVideo && (
              <div
                style={{
                  marginTop: '0.75rem',
                  padding: '0.55rem 0.75rem',
                  background: 'var(--bg-light-blue)',
                  border: '1px solid #BFDBFE',
                  borderRadius: 'var(--radius-sm)',
                  fontSize: '0.8rem',
                }}
              >
                <div style={{ fontWeight: 600, marginBottom: '0.2rem' }}>{selectedVideo.filename}</div>
                <div className="mono" style={{ color: '#2563EB' }}>
                  {selectedVideo.width}×{selectedVideo.height} · {selectedVideo.fps} FPS · {selectedVideo.duration_sec}s
                </div>
              </div>
            )}

            {uploadedVideos.length > 1 && (
              <div className="form-group" style={{ marginTop: '0.75rem', marginBottom: 0 }}>
                <label className="form-label">Saved Videos</label>
                <select
                  className="form-select"
                  value={selectedVideo?.video_id || ''}
                  disabled={videoBusyProcessing}
                  onChange={(e) => {
                    const found = uploadedVideos.find((v) => v.video_id === e.target.value);
                    if (found) setSelectedVideo(found);
                  }}
                >
                  {uploadedVideos.map((v) => (
                    <option key={v.video_id} value={v.video_id}>
                      {v.filename} ({v.width}×{v.height})
                    </option>
                  ))}
                </select>
              </div>
            )}
          </div>

          <div className="card">
            <div className="card-title">Processing Controls & Outputs</div>
            {activeIsVideo && (
              <div style={{ marginBottom: '0.8rem' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.78rem', marginBottom: '0.25rem' }}>
                  <span>Processing Progress ({liveStats?.frames_processed || 0} / {liveStats?.total_frames || 0} frames)</span>
                  <span className="mono">{liveStats?.progress_pct ?? 0}%</span>
                </div>
                <div style={{ height: 8, background: '#E2E8F0', borderRadius: 999, overflow: 'hidden' }}>
                  <div
                    style={{
                      width: `${liveStats?.progress_pct ?? 0}%`,
                      height: '100%',
                      background: 'linear-gradient(90deg, #2563EB, #16A34A)',
                      transition: 'width 0.25s ease',
                    }}
                  />
                </div>
              </div>
            )}
            <div className="btn-group">
              <button
                type="button"
                className="btn btn-primary"
                onClick={handleStart}
                disabled={!selectedVideo || isActiveSession || busy}
              >
                <Play size={15} /> Start Processing
              </button>
              {videoBusyProcessing && procStatus === 'running' && (
                <button type="button" className="btn btn-warning" onClick={() => api.pauseProcessing()}>
                  <Pause size={15} /> Pause
                </button>
              )}
              {videoBusyProcessing && procStatus === 'paused' && (
                <button type="button" className="btn btn-success" onClick={() => api.resumeProcessing()}>
                  <Play size={15} /> Resume
                </button>
              )}
              {videoBusyProcessing && (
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

            {canDownloadProcessed && (
              <div className="btn-group" style={{ marginTop: '0.85rem', paddingTop: '0.85rem', borderTop: '1px solid var(--border-color)' }}>
                <button
                  type="button"
                  className="btn btn-success"
                  onClick={() =>
                    triggerDownload(
                      api.getProcessedVideoDownloadUrl(liveStats.session_id),
                      `fruitvision_processed_${liveStats.session_id.slice(0, 8)}.mp4`
                    )
                  }
                >
                  <Download size={15} /> Download Processed Video
                </button>
                <button
                  type="button"
                  className="btn btn-outline"
                  onClick={() =>
                    triggerDownload(
                      api.getSessionDownloadUrl(liveStats.session_id, 'csv'),
                      `fruitvision_session_${liveStats.session_id.slice(0, 8)}.csv`
                    )
                  }
                >
                  <FileSpreadsheet size={15} /> Save / Export Results (CSV)
                </button>
              </div>
            )}
          </div>
        </div>
      </div>

      <ModuleDashboard sourceType="video" liveStats={liveStats} title="Video Processing Summary & Counts" />
    </div>
  );
}
