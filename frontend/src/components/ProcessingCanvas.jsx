import React from 'react';
import { Activity, Clock, Cpu, Film } from 'lucide-react';
import StatusBadge from './StatusBadge';

export default function ProcessingCanvas({
  frameSrc,
  videoPreviewUrl,
  boundary,
  showPreviewOverlay,
  status,
  fps,
  processingTimeSec,
  progressPct,
  inputSourceLabel,
  placeholderTitle,
  placeholderSubtitle,
}) {
  const showProcessedFrame = Boolean(frameSrc);
  const orient = boundary?.orientation || 'vertical';
  const posPct = Math.round((boundary?.position ?? 0.6) * 100);
  const dir = boundary?.direction || (orient === 'vertical' ? 'left_to_right' : 'top_to_bottom');

  const isReversed =
    (orient === 'vertical' && dir === 'right_to_left') ||
    (orient === 'horizontal' && dir === 'bottom_to_top');

  return (
    <div className="card" style={{ padding: '1rem 1.15rem' }}>
      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: '0.6rem',
          marginBottom: '0.75rem',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
          <span style={{ fontWeight: 700, fontSize: '0.96rem', color: 'var(--text-primary)' }}>
            Live Detection
          </span>
          <StatusBadge status={status} />
          {inputSourceLabel && <span className="badge badge-info">{inputSourceLabel}</span>}
        </div>

        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: '1rem',
            fontSize: '0.82rem',
            color: 'var(--text-secondary)',
          }}
        >
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
            <Activity size={15} color="#16A34A" />
            <strong className="mono" style={{ color: 'var(--text-primary)' }}>
              {Number(fps || 0).toFixed(1)} FPS
            </strong>
          </span>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
            <Clock size={15} color="#2563EB" />
            <strong className="mono" style={{ color: 'var(--text-primary)' }}>
              {Number(processingTimeSec || 0).toFixed(1)}s
            </strong>
          </span>
          {progressPct > 0 && (
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
              <Film size={15} color="#F59E0B" />
              <strong className="mono" style={{ color: 'var(--text-primary)' }}>
                {progressPct}%
              </strong>
            </span>
          )}
        </div>
      </div>

      <div className="video-stage">
        {showProcessedFrame ? (
          <img src={frameSrc} alt="Processed conveyor stream" />
        ) : videoPreviewUrl ? (
          <video src={videoPreviewUrl} controls muted playsInline />
        ) : (
          <div className="video-placeholder">
            <Cpu size={36} color="#38BDF8" style={{ marginBottom: '0.5rem', opacity: 0.9 }} />
            <div style={{ fontWeight: 600, fontSize: '0.95rem', color: '#FFFFFF' }}>
              {placeholderTitle || 'No Active Stream'}
            </div>
          </div>
        )}

        {/* Interactive Boundary Preview Overlay when not running backend-annotated frames */}
        {showPreviewOverlay && (
          <div className="boundary-preview-overlay">
            {orient === 'vertical' ? (
              <>
                <div
                  style={{
                    position: 'absolute',
                    top: 0,
                    bottom: 0,
                    left: isReversed ? `${posPct}%` : 0,
                    width: isReversed ? `${100 - posPct}%` : `${posPct}%`,
                    background: 'rgba(37, 99, 235, 0.08)',
                  }}
                />
                <div
                  style={{
                    position: 'absolute',
                    top: 0,
                    bottom: 0,
                    left: isReversed ? 0 : `${posPct}%`,
                    width: isReversed ? `${posPct}%` : `${100 - posPct}%`,
                    background: 'rgba(22, 163, 74, 0.08)',
                  }}
                />
                <div
                  style={{
                    position: 'absolute',
                    top: 0,
                    bottom: 0,
                    left: `${posPct}%`,
                    width: '3px',
                    background: '#F59E0B',
                    boxShadow: '0 0 8px rgba(245, 158, 11, 0.6)',
                  }}
                />
              </>
            ) : (
              <>
                <div
                  style={{
                    position: 'absolute',
                    left: 0,
                    right: 0,
                    top: isReversed ? `${posPct}%` : 0,
                    height: isReversed ? `${100 - posPct}%` : `${posPct}%`,
                    background: 'rgba(37, 99, 235, 0.08)',
                  }}
                />
                <div
                  style={{
                    position: 'absolute',
                    left: 0,
                    right: 0,
                    top: isReversed ? 0 : `${posPct}%`,
                    height: isReversed ? `${posPct}%` : `${100 - posPct}%`,
                    background: 'rgba(22, 163, 74, 0.08)',
                  }}
                />
                <div
                  style={{
                    position: 'absolute',
                    left: 0,
                    right: 0,
                    top: `${posPct}%`,
                    height: '3px',
                    background: '#F59E0B',
                    boxShadow: '0 0 8px rgba(245, 158, 11, 0.6)',
                  }}
                />
              </>
            )}
          </div>
        )}
      </div>

      {/* Region Color Legend */}
      <div className="legend-bar" style={{ marginTop: '0.75rem' }}>
        <span className="legend-item">
          <span className="legend-dot" style={{ background: '#2563EB' }} />
          <span>Before Boundary: Detection</span>
        </span>
        <span className="legend-item">
          <span className="legend-dot" style={{ background: '#16A34A' }} />
          <span>After Boundary: Counting</span>
        </span>
        <span className="legend-item">
          <span className="legend-dot" style={{ background: '#F59E0B' }} />
          <span>Boundary ({posPct}%)</span>
        </span>
      </div>
    </div>
  );
}
