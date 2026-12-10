import React from 'react';
import { Sparkles } from 'lucide-react';

const FRUIT_STYLE = {
  apple: { accent: '#EF4444' },
  orange: { accent: '#F97316' },
  banana: { accent: '#EAB308' },
  mango: { accent: '#F59E0B' },
  grapes: { accent: '#8B5CF6' },
  other: { accent: '#2563EB' },
};

const DEFAULT_CATEGORIES = [
  { key: 'apple', category: 'Apple', detected: 0, counted: 0 },
  { key: 'orange', category: 'Orange', detected: 0, counted: 0 },
  { key: 'banana', category: 'Banana', detected: 0, counted: 0 },
  { key: 'mango', category: 'Mango', detected: 0, counted: 0 },
  { key: 'grapes', category: 'Grapes', detected: 0, counted: 0 },
];

export default function FruitCountCards({ categoryStats, title = 'Fruit Counts' }) {
  const rows =
    categoryStats && categoryStats.length > 0 ? categoryStats : DEFAULT_CATEGORIES;

  return (
    <div className="card">
      <div className="card-title">
        <Sparkles size={18} color="#2563EB" />
        {title}
      </div>

      <div className={rows.length > 5 ? 'grid-6' : 'grid-5'}>
        {rows.map((row) => {
          const st = FRUIT_STYLE[row.key] || FRUIT_STYLE.other;
          return (
            <div
              key={row.key}
              className="fruit-card"
              style={{ borderTop: `3px solid ${st.accent}` }}
            >
              <div className="fruit-card-header">
                <span>{row.category}</span>
                <span
                  style={{
                    width: 10,
                    height: 10,
                    borderRadius: '999px',
                    background: st.accent,
                    boxShadow: `0 0 8px ${st.accent}`,
                  }}
                />
              </div>
              <div className="fruit-card-value mono" style={{ color: '#2563EB' }}>
                {row.counted}
              </div>
              <div className="fruit-card-meta">
                <span>Counted</span>
                <span className="mono" style={{ fontWeight: 600, color: 'var(--text-primary)' }}>
                  Detected: {row.detected}
                </span>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
