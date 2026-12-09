import React from 'react';
import './StatusBadge.css';

export default function StatusBadge({ status, risk, variant, size = 'md', className = '' }) {
  const value = status || risk || variant || 'unknown';
  const normalized = String(value).toLowerCase().replace(/[\s-]/g, '_');

  // Determine variant styling
  let badgeClass = 'badge-default';

  if (risk) {
    if (normalized === 'low') badgeClass = 'badge-risk-low';
    else if (normalized === 'medium') badgeClass = 'badge-risk-medium';
    else if (normalized === 'high') badgeClass = 'badge-risk-high';
    else if (normalized === 'critical') badgeClass = 'badge-risk-critical';
  } else {
    switch (normalized) {
      case 'approved':
      case 'completed':
      case 'verified':
      case 'passed':
      case 'low':
        badgeClass = 'badge-success';
        break;
      case 'reviewed':
      case 'matched':
      case 'open':
        badgeClass = 'badge-info';
        break;
      case 'validated':
      case 'extracted':
      case 'partially_matched':
      case 'in_progress':
      case 'medium':
        badgeClass = 'badge-warning';
        break;
      case 'rejected':
      case 'failed':
      case 'duplicate':
      case 'cancelled':
      case 'high':
      case 'critical':
        badgeClass = 'badge-error';
        break;
      case 'processing':
      case 'uploading':
        badgeClass = 'badge-processing';
        break;
      case 'uploaded':
      case 'draft':
      default:
        badgeClass = 'badge-neutral';
        break;
    }
  }

  const formatText = (text) => {
    return String(text)
      .replace(/_/g, ' ')
      .replace(/\b\w/g, (c) => c.toUpperCase());
  };

  return (
    <span className={`status-badge ${badgeClass} badge-${size} ${className}`}>
      {badgeClass === 'badge-processing' && <span className="status-badge-dot pulse" />}
      <span className="status-badge-text">{formatText(value)}</span>
    </span>
  );
}
