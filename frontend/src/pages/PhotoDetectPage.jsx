import React, { useRef, useState } from 'react';
import {
  AlertTriangle,
  Download,
  FileSpreadsheet,
  Image as ImageIcon,
  Play,
  RotateCcw,
  UploadCloud,
} from 'lucide-react';
import { api } from '../services/api';
import BoundaryControls from '../components/BoundaryControls';
import ProcessingCanvas from '../components/ProcessingCanvas';
import ModuleDashboard from '../components/ModuleDashboard';

export default function PhotoDetectPage({
  liveStats,
  liveFrame,
  onBoundaryChange,
  onBoundarySave,
  onPhotoResult,
}) {
  const [selectedFile, setSelectedFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState(null);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const inputRef = useRef(null);

  const handleSelected = (file) => {
    if (!file) return;
    const ext = file.name.split('.').pop()?.toLowerCase();
    if (!['jpg', 'jpeg', 'png', 'webp', 'bmp'].includes(ext)) {
      setError('Unsupported format. Upload JPG, PNG, WEBP, or BMP.');
      return;
    }
    setError('');
    setSelectedFile(file);
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl(URL.createObjectURL(file));
  };

  const handleDetect = async () => {
    if (!selectedFile) return;
    setBusy(true);
    setError('');
    try {
      const res = await api.detectPhoto(selectedFile, liveStats?.boundary);
      if (onPhotoResult) {
        onPhotoResult(res?.frame, res?.stats);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const procStatus = liveStats?.status || 'idle';
  const isActiveSession = procStatus === 'running' || procStatus === 'paused';
  const activeIsPhoto = liveStats?.input_source === 'photo';
  const displayedFrame = activeIsPhoto && liveFrame ? liveFrame : previewUrl;
  const activeTracks = activeIsPhoto ? liveStats?.active_tracks || [] : [];
  const canDownloadProcessed = activeIsPhoto && liveStats?.session_id && procStatus === 'completed';

  const triggerDownload = (url, filename) => {
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      <div className="page-header" style={{ marginBottom: 0 }}>
        <h1 className="page-title">Photo Processing</h1>
        <span className="badge badge-info">JPG · PNG · WEBP · BMP</span>
      </div>

      {error && (
        <div className="alert alert-error" style={{ marginBottom: 0 }}>
          <AlertTriangle size={18} />
          <span>{error}</span>
        </div>
      )}

      <div className="monitor-grid">
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.15rem' }}>
          <ProcessingCanvas
            frameSrc={displayedFrame}
            boundary={liveStats?.boundary}
            showPreviewOverlay={Boolean(previewUrl) && !(activeIsPhoto && liveFrame)}
            status={activeIsPhoto ? procStatus : 'idle'}
            fps={activeIsPhoto ? liveStats?.fps : 0}
            processingTimeSec={activeIsPhoto ? liveStats?.processing_time_sec : 0}
            progressPct={0}
            inputSourceLabel={
              activeIsPhoto
                ? 'Uploaded Photo'
                : selectedFile
                ? selectedFile.name
                : 'No Photo'
            }
          />

          <BoundaryControls
            boundary={liveStats?.boundary}
            onChange={onBoundaryChange}
            onSave={onBoundarySave}
          />
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.15rem' }}>
          <div className="card">
            <div className="card-title">
              <ImageIcon size={18} color="#2563EB" />
              Upload Image
            </div>

            <div
              className={`dropzone${dragging ? ' dragging' : ''}`}
              onClick={() => !isActiveSession && inputRef.current?.click()}
              onDragOver={(e) => {
                e.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragging(false);
                if (!isActiveSession) handleSelected(e.dataTransfer.files?.[0]);
              }}
            >
              <UploadCloud size={26} color="#2563EB" style={{ marginBottom: '0.35rem' }} />
              <div style={{ fontWeight: 600, fontSize: '0.9rem' }}>
                Drop image or <span style={{ color: '#2563EB', textDecoration: 'underline' }}>Browse</span>
              </div>
              <input
                ref={inputRef}
                type="file"
                accept=".jpg,.jpeg,.png,.webp,.bmp,image/*"
                style={{ display: 'none' }}
                onChange={(e) => handleSelected(e.target.files?.[0])}
              />
            </div>

            {selectedFile && (
              <div
                style={{
                  marginTop: '0.75rem',
                  padding: '0.55rem 0.75rem',
                  background: 'var(--bg-light-blue)',
                  border: '1px solid #BFDBFE',
                  borderRadius: 'var(--radius-sm)',
                  fontSize: '0.8rem',
                  display: 'flex',
                  justifyContent: 'space-between',
                }}
              >
                <span style={{ fontWeight: 600 }}>{selectedFile.name}</span>
                <span className="mono" style={{ color: '#2563EB' }}>
                  {Math.max(1, Math.round(selectedFile.size / 1024))} KB
                </span>
              </div>
            )}

            <div className="btn-group" style={{ marginTop: '0.85rem' }}>
              <button
                type="button"
                className="btn btn-primary"
                onClick={handleDetect}
                disabled={!selectedFile || isActiveSession || busy}
              >
                <Play size={15} /> {busy ? 'Processing...' : 'Process Image'}
              </button>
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
                      api.getProcessedPhotoDownloadUrl(liveStats.session_id),
                      `fruitvision_processed_${liveStats.session_id.slice(0, 8)}.jpg`
                    )
                  }
                >
                  <Download size={15} /> Download Processed Image
                </button>
                <button
                  type="button"
                  className="btn btn-outline"
                  onClick={() =>
                    triggerDownload(
                      api.getSessionDownloadUrl(liveStats.session_id, 'json'),
                      `fruitvision_photo_result_${liveStats.session_id.slice(0, 8)}.json`
                    )
                  }
                >
                  <FileSpreadsheet size={15} /> Save / Export Results
                </button>
              </div>
            )}
          </div>

          <div className="card">
            <div className="card-title">Individual Fruit Identification & Confidence</div>
            <div className="table-wrap" style={{ maxHeight: 240 }}>
              <table>
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Fruit Category</th>
                    <th>Confidence</th>
                    <th>Mask Area</th>
                  </tr>
                </thead>
                <tbody>
                  {activeTracks.length === 0 ? (
                    <tr>
                      <td colSpan={4} style={{ textAlign: 'center', color: 'var(--text-muted)' }}>
                        Process an image to inspect individual fruit scores.
                      </td>
                    </tr>
                  ) : (
                    activeTracks.map((t) => (
                      <tr key={t.track_id}>
                        <td className="mono">#{t.track_id}</td>
                        <td style={{ textTransform: 'capitalize', fontWeight: 600 }}>{t.category}</td>
                        <td className="mono" style={{ color: '#2563EB', fontWeight: 700 }}>
                          {Math.round((t.confidence || 0) * 100)}%
                        </td>
                        <td className="mono">{t.mask_area_px || 0} px</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>

      <ModuleDashboard sourceType="photo" liveStats={liveStats} title="Photo Fruit Count by Category" />
    </div>
  );
}
