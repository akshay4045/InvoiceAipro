import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ClipboardCheck,
  Check,
  X,
  Eye,
  Search,
  RefreshCw,
  FileText,
  AlertCircle,
  Clock,
  ShieldAlert,
  DollarSign,
  TrendingUp,
  XCircle,
  CheckCircle2,
} from 'lucide-react';
import { invoicesApi } from '../api/endpoints';
import { useToast } from '../context/ToastContext';
import DataTable from '../components/common/DataTable';
import StatusBadge from '../components/common/StatusBadge';
import LoadingSpinner from '../components/common/LoadingSpinner';
import EmptyState from '../components/common/EmptyState';
import Modal from '../components/common/Modal';
import { MetricCard } from '../components/common/Card';
import './InvoiceReview.css';

/**
 * Format currency
 */
function formatCurrency(amount, currency = 'USD') {
  if (amount === null || amount === undefined || isNaN(amount)) return '$0.00';
  try {
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: currency || 'USD',
      minimumFractionDigits: 2,
    }).format(amount);
  } catch {
    return `$${Number(amount).toFixed(2)}`;
  }
}

/**
 * Confidence percentage bar component
 */
function ConfidenceBar({ score }) {
  const num = score !== undefined && score !== null ? (Number(score) > 1 ? Number(score) / 100 : Number(score)) : 0.92;
  const pct = Math.round(num * 100);

  let fillClass = 'low';
  if (num > 0.8) fillClass = 'high';
  else if (num > 0.5) fillClass = 'medium';

  return (
    <div className="confidence-cell-wrap" title={`AI Confidence: ${pct}%`}>
      <div className="confidence-progress-bar">
        <div className={`confidence-progress-fill ${fillClass}`} style={{ width: `${pct}%` }} />
      </div>
      <span className="confidence-pct-text">{pct}%</span>
    </div>
  );
}

export default function InvoiceReview() {
  const navigate = useNavigate();
  const toast = useToast();

  const [invoices, setInvoices] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [error, setError] = useState(null);

  // Filters
  const [statusFilter, setStatusFilter] = useState('');
  const [riskFilter, setRiskFilter] = useState('');
  const [searchTerm, setSearchTerm] = useState('');

  // Quick Approve Modal
  const [approveItem, setApproveItem] = useState(null);
  const [approvalNotes, setApprovalNotes] = useState('');
  const [isApproving, setIsApproving] = useState(false);

  // Quick Reject Modal
  const [rejectItem, setRejectItem] = useState(null);
  const [rejectionNotes, setRejectionNotes] = useState('');
  const [rejectionReason, setRejectionReason] = useState('validation_inconsistency');
  const [isRejecting, setIsRejecting] = useState(false);

  /**
   * Fetch invoices requiring human review
   */
  const fetchReviewQueue = useCallback(
    async (showLoading = true) => {
      if (showLoading) setIsLoading(true);
      else setIsRefreshing(true);
      setError(null);

      try {
        // Request invoices matching pending review statuses
        const params = {};
        if (statusFilter) {
          params.status = statusFilter;
        }
        if (riskFilter) {
          params.risk_level = riskFilter;
        }
        if (searchTerm.trim()) {
          params.search = searchTerm.trim();
        }

        const response = await invoicesApi.list(params);

        let items = [];
        if (Array.isArray(response)) {
          items = response;
        } else if (response && Array.isArray(response.items)) {
          items = response.items;
        } else if (response && Array.isArray(response.data)) {
          items = response.data;
        }

        // If no explicit filter is applied, refine to queue items that need review
        if (!statusFilter) {
          const reviewStatuses = ['extracted', 'validated', 'needs_review', 'partially_matched', 'uploaded'];
          const pendingItems = items.filter((inv) =>
            reviewStatuses.includes(inv.status) || (inv.status !== 'approved' && inv.status !== 'rejected')
          );
          setInvoices(pendingItems.length > 0 || items.length === 0 ? pendingItems : items);
        } else {
          setInvoices(items);
        }
      } catch (err) {
        console.error('Failed to load review queue:', err);
        const errMsg = err.message || 'Failed to load review queue.';
        setError(errMsg);
        toast.error(errMsg, 'Queue Error');
      } finally {
        setIsLoading(false);
        setIsRefreshing(false);
      }
    },
    [statusFilter, riskFilter, searchTerm, toast]
  );

  useEffect(() => {
    fetchReviewQueue(true);
  }, [fetchReviewQueue]);

  /**
   * Quick approve execution
   */
  const handleConfirmApprove = async () => {
    if (!approveItem) return;
    setIsApproving(true);
    try {
      await invoicesApi.approve(approveItem.id, approvalNotes);
      toast.success(
        `Invoice ${approveItem.invoice_number || approveItem.id} approved.`,
        'Approval Successful'
      );
      setApproveItem(null);
      setApprovalNotes('');
      fetchReviewQueue(false);
    } catch (err) {
      console.error('Approval failed:', err);
      toast.error(err.message || 'Failed to approve invoice.', 'Approval Error');
    } finally {
      setIsApproving(false);
    }
  };

  /**
   * Quick reject execution
   */
  const handleConfirmReject = async () => {
    if (!rejectItem) return;
    if (!rejectionNotes.trim()) {
      toast.warning('Please enter rejection notes explaining the discrepancy.', 'Reason Required');
      return;
    }

    setIsRejecting(true);
    try {
      const fullNotes = `[${rejectionReason}] ${rejectionNotes.trim()}`;
      await invoicesApi.reject(rejectItem.id, fullNotes);
      toast.success(
        `Invoice ${rejectItem.invoice_number || rejectItem.id} rejected.`,
        'Invoice Rejected'
      );
      setRejectItem(null);
      setRejectionNotes('');
      fetchReviewQueue(false);
    } catch (err) {
      console.error('Rejection failed:', err);
      toast.error(err.message || 'Failed to reject invoice.', 'Rejection Error');
    } finally {
      setIsRejecting(false);
    }
  };

  // Queue metrics
  const queueStats = useMemo(() => {
    const totalPending = invoices.length;
    const totalValue = invoices.reduce((sum, inv) => sum + (Number(inv.total_amount) || 0), 0);
    const highRisk = invoices.filter(
      (inv) => inv.risk_level === 'high' || inv.risk_level === 'critical'
    ).length;
    const lowRisk = invoices.filter((inv) => inv.risk_level === 'low').length;

    return { totalPending, totalValue, highRisk, lowRisk };
  }, [invoices]);

  // Columns definition
  const columns = useMemo(
    () => [
      {
        key: 'invoice_number',
        label: 'Invoice #',
        sortable: true,
        width: '180px',
        render: (value) => (
          <div className="invoice-number-cell" title={value}>
            <FileText size={16} className="text-muted" />
            <span>{value || 'INV-UNASSIGNED'}</span>
          </div>
        ),
      },
      {
        key: 'vendor_name',
        label: 'Vendor',
        sortable: true,
        render: (value) => (
          <div className="vendor-cell" title={value}>
            {value || 'Unknown Vendor'}
          </div>
        ),
      },
      {
        key: 'total_amount',
        label: 'Amount',
        sortable: true,
        align: 'right',
        width: '130px',
        render: (value, row) => (
          <div className="amount-cell">{formatCurrency(value, row.currency)}</div>
        ),
      },
      {
        key: 'status',
        label: 'Status',
        sortable: true,
        align: 'center',
        width: '140px',
        render: (value) => <StatusBadge status={value} size="sm" />,
      },
      {
        key: 'risk_level',
        label: 'Risk',
        sortable: true,
        align: 'center',
        width: '120px',
        render: (value) => <StatusBadge risk={value || 'low'} size="sm" />,
      },
      {
        key: 'confidence',
        label: 'Confidence',
        sortable: false,
        width: '150px',
        render: (_, row) => (
          <ConfidenceBar score={row.extraction_confidence ?? row.ocr_confidence} />
        ),
      },
      {
        key: 'actions',
        label: 'Actions',
        sortable: false,
        align: 'center',
        width: '140px',
        render: (_, row) => (
          <div className="review-actions-wrap" onClick={(e) => e.stopPropagation()}>
            <button
              type="button"
              className="quick-btn approve"
              title="Quick Approve"
              onClick={() => {
                setApproveItem(row);
                setApprovalNotes('');
              }}
              aria-label="Approve invoice"
            >
              <Check size={16} />
            </button>

            <button
              type="button"
              className="quick-btn reject"
              title="Quick Reject"
              onClick={() => {
                setRejectItem(row);
                setRejectionNotes('');
              }}
              aria-label="Reject invoice"
            >
              <X size={16} />
            </button>

            <button
              type="button"
              className="quick-btn view"
              title="View Invoice Detail"
              onClick={() => navigate(`/invoices/${row.id}`)}
              aria-label="View detail"
            >
              <Eye size={16} />
            </button>
          </div>
        ),
      },
    ],
    [navigate]
  );

  return (
    <div className="invoice-review-page">
      {/* Header */}
      <div className="review-header">
        <div className="review-header-left">
          <div className="review-title-wrap">
            <h1 className="review-title">
              <ClipboardCheck size={28} style={{ color: 'var(--primary-600)' }} />
              Invoice Review Queue
            </h1>
            <span className="review-pending-badge">
              <Clock size={12} style={{ marginRight: '4px' }} />
              {queueStats.totalPending} Pending Approval
            </span>
          </div>
          <p className="review-subtitle">
            Review invoices flagged for verification, risk anomalies, or low confidence extractions.
          </p>
        </div>

        <div className="review-header-actions">
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => fetchReviewQueue(false)}
            disabled={isLoading || isRefreshing}
            title="Refresh review queue"
          >
            <RefreshCw size={15} className={isRefreshing ? 'animate-spin' : ''} />
            Refresh Queue
          </button>
        </div>
      </div>

      {/* Metrics Row */}
      <div className="review-metrics-grid">
        <MetricCard
          icon={Clock}
          title="Invoices Awaiting Review"
          value={queueStats.totalPending}
          subtitle="Ready for manual decision"
          colorScheme="warning"
        />
        <MetricCard
          icon={DollarSign}
          title="Total Queue Value"
          value={formatCurrency(queueStats.totalValue)}
          subtitle="Pending disbursement"
          colorScheme="primary"
        />
        <MetricCard
          icon={ShieldAlert}
          title="High Risk Pending"
          value={queueStats.highRisk}
          subtitle="Audit required before approval"
          colorScheme="error"
          onClick={() => setRiskFilter('high')}
        />
        <MetricCard
          icon={CheckCircle2}
          title="Low Risk / Fast-Track"
          value={queueStats.lowRisk}
          subtitle="Eligible for quick approve"
          colorScheme="success"
          onClick={() => setRiskFilter('low')}
        />
      </div>

      {/* Filter Bar */}
      <div className="review-filter-bar">
        <div className="review-filter-controls">
          <div className="search-input-wrap">
            <Search size={16} />
            <input
              type="text"
              placeholder="Search pending invoices by # or vendor..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
            />
          </div>

          <div className="filter-group">
            <label htmlFor="review-status" className="filter-label">
              Status:
            </label>
            <select
              id="review-status"
              className="filter-select"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
            >
              <option value="">All Reviewable Statuses</option>
              <option value="extracted">Extracted</option>
              <option value="validated">Validated</option>
              <option value="partially_matched">Partially Matched</option>
              <option value="uploaded">Uploaded</option>
            </select>
          </div>

          <div className="filter-group">
            <label htmlFor="review-risk" className="filter-label">
              Risk Level:
            </label>
            <select
              id="review-risk"
              className="filter-select"
              value={riskFilter}
              onChange={(e) => setRiskFilter(e.target.value)}
            >
              <option value="">All Risk Levels</option>
              <option value="low">Low Risk</option>
              <option value="medium">Medium Risk</option>
              <option value="high">High Risk</option>
              <option value="critical">Critical Risk</option>
            </select>
          </div>

          {(statusFilter || riskFilter || searchTerm) && (
            <button
              type="button"
              className="btn-clear-filters"
              onClick={() => {
                setStatusFilter('');
                setRiskFilter('');
                setSearchTerm('');
              }}
            >
              <X size={14} /> Reset
            </button>
          )}
        </div>
      </div>

      {/* Error alert */}
      {error && (
        <div className="upload-error-alert" style={{ margin: '0 0 16px 0' }}>
          <AlertCircle size={16} />
          <span>{error}</span>
          <button
            type="button"
            className="btn btn-secondary"
            style={{ marginLeft: 'auto', padding: '4px 10px', fontSize: 'var(--text-xs)' }}
            onClick={() => fetchReviewQueue(true)}
          >
            Retry
          </button>
        </div>
      )}

      {/* DataTable */}
      <DataTable
        columns={columns}
        data={invoices}
        loading={isLoading}
        onRowClick={(row) => navigate(`/invoices/${row.id}`)}
        searchable={false}
        pagination={true}
        defaultPageSize={10}
        emptyTitle="No invoices pending review"
        emptyMessage="Great job! The review queue is completely clear. All invoices have been processed or approved."
        emptyIcon={ClipboardCheck}
      />

      {/* Quick Approve Modal */}
      <Modal
        isOpen={Boolean(approveItem)}
        onClose={() => !isApproving && setApproveItem(null)}
        title="Approve Invoice"
        size="md"
        footer={
          <div className="modal-footer-actions">
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => setApproveItem(null)}
              disabled={isApproving}
            >
              Cancel
            </button>
            <button
              type="button"
              className="btn btn-approve"
              onClick={handleConfirmApprove}
              disabled={isApproving}
            >
              {isApproving ? <LoadingSpinner size="sm" message="" /> : <Check size={16} />}
              Confirm Approval
            </button>
          </div>
        }
      >
        {approveItem && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
            <p style={{ fontSize: 'var(--text-sm)', color: 'var(--text-secondary)' }}>
              Are you sure you want to approve invoice{' '}
              <strong>{approveItem.invoice_number || 'INV-UNASSIGNED'}</strong> from{' '}
              <strong>{approveItem.vendor_name || 'Vendor'}</strong> for{' '}
              <strong>{formatCurrency(approveItem.total_amount, approveItem.currency)}</strong>?
            </p>

            <div className="modal-form-group">
              <label className="modal-form-label">Review / Approval Notes (Optional):</label>
              <textarea
                className="modal-textarea"
                placeholder="Optional notes for the invoice audit trail..."
                value={approvalNotes}
                onChange={(e) => setApprovalNotes(e.target.value)}
              />
            </div>
          </div>
        )}
      </Modal>

      {/* Quick Reject Modal */}
      <Modal
        isOpen={Boolean(rejectItem)}
        onClose={() => !isRejecting && setRejectItem(null)}
        title="Reject Invoice"
        size="md"
        footer={
          <div className="modal-footer-actions">
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => setRejectItem(null)}
              disabled={isRejecting}
            >
              Cancel
            </button>
            <button
              type="button"
              className="btn btn-reject"
              onClick={handleConfirmReject}
              disabled={isRejecting || !rejectionNotes.trim()}
            >
              {isRejecting ? <LoadingSpinner size="sm" message="" /> : <XCircle size={16} />}
              Confirm Rejection
            </button>
          </div>
        }
      >
        {rejectItem && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
            <p style={{ fontSize: 'var(--text-sm)', color: 'var(--text-secondary)' }}>
              Reject invoice <strong>{rejectItem.invoice_number || 'INV-UNASSIGNED'}</strong> from{' '}
              <strong>{rejectItem.vendor_name}</strong> ({formatCurrency(rejectItem.total_amount, rejectItem.currency)}).
            </p>

            <div className="modal-form-group">
              <label className="modal-form-label">Rejection Reason:</label>
              <select
                className="field-input"
                value={rejectionReason}
                onChange={(e) => setRejectionReason(e.target.value)}
              >
                <option value="validation_inconsistency">Mathematical / Validation Error</option>
                <option value="suspected_duplicate">Suspected Duplicate</option>
                <option value="po_variance">PO Variance Exceeds Threshold</option>
                <option value="illegible_scan">Illegible or Poor Quality Document</option>
                <option value="unregistered_vendor">Vendor Not Registered</option>
                <option value="other">Other</option>
              </select>
            </div>

            <div className="modal-form-group">
              <label className="modal-form-label">Reason Explanation (Required):</label>
              <textarea
                className="modal-textarea"
                placeholder="Explain the reason for rejecting this invoice..."
                value={rejectionNotes}
                onChange={(e) => setRejectionNotes(e.target.value)}
                required
              />
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
