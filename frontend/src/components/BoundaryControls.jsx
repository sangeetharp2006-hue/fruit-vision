import React, { useState } from 'react';
import { Check, Save, SlidersHorizontal } from 'lucide-react';

export default function BoundaryControls({ boundary, onChange, onSave }) {
  const [savedNotice, setSavedNotice] = useState(false);

  const orientation = boundary?.orientation || 'vertical';
  const position = boundary?.position ?? 0.6;
  const direction = boundary?.direction || 'any';
  const countingMode = boundary?.counting_mode || 'all_detected';

  const handleOrientationChange = (newOrient) => {
    onChange({ orientation: newOrient, position, direction: 'any', counting_mode: countingMode });
  };

  const handleSave = async () => {
    if (onSave) {
      await onSave({ orientation, position, direction, counting_mode: countingMode });
    }
    setSavedNotice(true);
    setTimeout(() => setSavedNotice(false), 2000);
  };

  return (
    <div className="card">
      <div className="card-title" style={{ justifyContent: 'space-between' }}>
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.5rem' }}>
          <SlidersHorizontal size={18} color="#2563EB" />
          Boundary Settings
        </span>
        <button
          type="button"
          className={`btn ${savedNotice ? 'btn-success' : 'btn-primary'}`}
          style={{ padding: '0.42rem 0.85rem', fontSize: '0.8rem' }}
          onClick={handleSave}
        >
          {savedNotice ? (
            <>
              <Check size={15} /> Saved
            </>
          ) : (
            <>
              <Save size={15} /> Save
            </>
          )}
        </button>
      </div>

      <div className="grid-4" style={{ gap: '0.85rem' }}>
        <div className="form-group" style={{ marginBottom: 0 }}>
          <label className="form-label">Counting Mode</label>
          <select
            className="form-select"
            value={countingMode}
            onChange={(e) =>
              onChange({ orientation, position, direction, counting_mode: e.target.value })
            }
          >
            <option value="all_detected">Every Detected Fruit (Once)</option>
            <option value="boundary_crossing">Boundary Crossing Only</option>
          </select>
        </div>

        <div className="form-group" style={{ marginBottom: 0 }}>
          <label className="form-label">Boundary Orientation</label>
          <select
            className="form-select"
            value={orientation}
            onChange={(e) => handleOrientationChange(e.target.value)}
          >
            <option value="vertical">Vertical Line</option>
            <option value="horizontal">Horizontal Line</option>
          </select>
        </div>

        <div className="form-group" style={{ marginBottom: 0 }}>
          <label className="form-label">Crossing Direction</label>
          <select
            className="form-select"
            value={direction}
            onChange={(e) =>
              onChange({ orientation, position, direction: e.target.value, counting_mode: countingMode })
            }
          >
            {orientation === 'vertical' ? (
              <>
                <option value="any">Either Direction</option>
                <option value="left_to_right">Left → Right</option>
                <option value="right_to_left">Right → Left</option>
              </>
            ) : (
              <>
                <option value="any">Either Direction</option>
                <option value="top_to_bottom">Top → Bottom</option>
                <option value="bottom_to_top">Bottom → Top</option>
              </>
            )}
          </select>
        </div>

        <div className="form-group" style={{ marginBottom: 0 }}>
          <label className="form-label">
            Boundary Position: <span className="mono">{Math.round(position * 100)}%</span>
          </label>
          <input
            type="range"
            min="10"
            max="90"
            step="1"
            value={Math.round(position * 100)}
            onChange={(e) =>
              onChange({
                orientation,
                position: Number(e.target.value) / 100,
                direction,
                counting_mode: countingMode,
              })
            }
            style={{ width: '100%', marginTop: '0.5rem', accentColor: '#2563EB' }}
          />
        </div>
      </div>
    </div>
  );
}
