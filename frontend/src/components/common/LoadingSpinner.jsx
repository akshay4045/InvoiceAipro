import React from 'react';
import { Loader2 } from 'lucide-react';

export default function LoadingSpinner({
  size = 'md',
  fullPage = false,
  message = 'Loading...',
  className = '',
}) {
  const pixelSizes = {
    sm: 18,
    md: 28,
    lg: 44,
  };

  const px = pixelSizes[size] || 28;

  const content = (
    <div
      style={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        gap: '12px',
        color: 'var(--text-secondary)',
        padding: fullPage ? '0' : '24px',
      }}
      className={className}
    >
      <Loader2
        size={px}
        style={{
          animation: 'spin 1s linear infinite',
          color: 'var(--primary-600)',
        }}
      />
      {message && (
        <span
          style={{
            fontSize: size === 'sm' ? 'var(--text-xs)' : 'var(--text-sm)',
            fontWeight: 500,
            color: 'var(--text-secondary)',
          }}
        >
          {message}
        </span>
      )}
      <style>{`
        @keyframes spin {
          from { transform: rotate(0deg); }
          to { transform: rotate(360deg); }
        }
      `}</style>
    </div>
  );

  if (fullPage) {
    return (
      <div
        style={{
          minHeight: '60vh',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          width: '100%',
        }}
      >
        {content}
      </div>
    );
  }

  return content;
}
