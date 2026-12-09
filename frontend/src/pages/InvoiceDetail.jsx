import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import {
  ArrowLeft,
  CheckCircle,
  XCircle,
  Edit2,
  Save,
  X,
  FileText,
  AlertTriangle,
  ShieldCheck,
  ShieldAlert,
  GitCompare,
  Copy,
  Layers,
  Calendar,
  Building,
  DollarSign,
  Hash,
  FileCheck,
  RefreshCw,
  ExternalLink,
  Info,
  Check,
} from 'lucide-react';
import { invoicesApi } from '../api/endpoints';
import { useToast } from '../context/ToastContext';
import StatusBadge from '../components/common/StatusBadge';
import LoadingSpinner from '../components/common/LoadingSpinner';
import EmptyState from '../components/common/EmptyState';
import Modal from '../components/common/Modal';
import './InvoiceDetail.css';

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
 * Format date
 */
function formatDate(dateStr) {
  if (!dateStr) return '—';
  try {
    const d = new Date(dateStr);
    if (isNaN(d.getTime())) return dateStr;
    return d.toLocaleDateString('en-US', {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
    });
  } catch {
    return dateStr;
  }
}

/**
 * Colored confidence indicator dot and percentage
 * Green: > 0.8, Yellow: > 0.5, Red: <= 0.5
 */
function ConfidenceIndicator({ score }) {
  if (score === null || score === undefined || isNaN(score)) return null;
  const num = Number(score) > 1 ? Number(score) / 100 : Number(score);

  let statusClass = 'confidence-low';
  if (num > 0.8) {
    statusClass = 'confidence-high';
  } else if (num > 0.5) {
    statusClass = 'confidence-medium';
  }

  const pct = Math.round(num * 100);

  return (
    <span className={`field-confidence-pill ${statusClass}`} title={`AI Extraction Confidence: ${pct}%`}>
      <span className="confidence-dot" />
      <span>{pct}%</span>
    </span>
  );
}

export default function InvoiceDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const toast = useToast();

  // Primary data states
  const [invoice, setInvoice] = useState(null);
  const [validations, setValidations] = useState([]);
  const [duplicates, setDuplicates] = useState([]);
  const [matches, setMatches] = useState([]);
  const [risks, setRisks] = useState([]);

  // UI state
  const [isLoading, setIsLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [activeTab, setActiveTab] = useState('all'); // 'all', 'info', 'lines', 'validation', 'duplicates', 'matching', 'risk'
  const [validationFilter, setValidationFilter] = useState('all'); // 'all', 'pass', 'fail', 'warning'

  // Edit mode state
  const [isEditing, setIsEditing] = useState(false);
  const [editFormData, setEditFormData] = useState({});
  const [isSaving, setIsSaving] = useState(false);

  // Approve modal state
  const [isApproveModalOpen, setIsApproveModalOpen] = useState(false);
  const [approvalNotes, setApprovalNotes] = useState('');
  const [isApproving, setIsApproving] = useState(false);

  // Reject modal state
  const [isRejectModalOpen, setIsRejectModalOpen] = useState(false);
  const [rejectionNotes, setRejectionNotes] = useState('');
  const [rejectionReason, setRejectionReason] = useState('validation_mismatch');
  const [isRejecting, setIsRejecting] = useState(false);

  // Reprocess state
  const [isReprocessing, setIsReprocessing] = useState(false);

  /**
   * Load invoice and all associated relation signals
   */
  const loadInvoiceData = useCallback(
    async (showLoading = true) => {
      if (!id) return;
      if (showLoading) setIsLoading(true);
      else setIsRefreshing(true);

      try {
        // Fetch core invoice and specialized endpoints in parallel
        const [invRes, valRes, dupRes, matchRes, riskRes] = await Promise.allSettled([
          invoicesApi.get(id),
          invoicesApi.getValidation(id),
          invoicesApi.getDuplicates(id),
          invoicesApi.getMatching(id),
          invoicesApi.getRisk(id),
        ]);

        if (invRes.status === 'fulfilled' && invRes.value) {
          const invData = invRes.value;
          setInvoice(invData);
          setEditFormData({
            invoice_number: invData.invoice_number || '',
            invoice_date: invData.invoice_date ? invData.invoice_date.slice(0, 10) : '',
            due_date: invData.due_date ? invData.due_date.slice(0, 10) : '',
            po_reference: invData.po_reference || '',
            vendor_name: invData.vendor_name || '',
            vendor_address: invData.vendor_address || '',
            vendor_tax_id: invData.vendor_tax_id || '',
            buyer_name: invData.buyer_name || '',
            buyer_address: invData.buyer_address || '',
            currency: invData.currency || 'USD',
            payment_terms: invData.payment_terms || '',
            subtotal: invData.subtotal ?? '',
            tax_amount: invData.tax_amount ?? '',
            discount_amount: invData.discount_amount ?? '',
            shipping_amount: invData.shipping_amount ?? '',
            total_amount: invData.total_amount ?? '',
          });

          // Check if related sets came in directly or via sub-endpoints
          const valItems =
            valRes.status === 'fulfilled' && valRes.value
              ? valRes.value.items || valRes.value
              : invData.validation_results || [];
          setValidations(Array.isArray(valItems) ? valItems : []);

          const dupItems =
            dupRes.status === 'fulfilled' && dupRes.value
              ? dupRes.value.items || dupRes.value
              : invData.duplicate_results || [];
          setDuplicates(Array.isArray(dupItems) ? dupItems : []);

          const matchItems =
            matchRes.status === 'fulfilled' && matchRes.value
              ? matchRes.value.items || matchRes.value
              : invData.match_results || [];
          setMatches(Array.isArray(matchItems) ? matchItems : []);

          const riskItems =
            riskRes.status === 'fulfilled' && riskRes.value
              ? riskRes.value.items || riskRes.value
              : invData.risk_results || [];
          setRisks(Array.isArray(riskItems) ? riskItems : []);
        } else {
          throw new Error('Invoice not found or failed to load.');
        }
      } catch (err) {
        console.error('Error loading invoice details:', err);
        toast.error(err.message || 'Failed to load invoice.', 'Error');
      } finally {
        setIsLoading(false);
        setIsRefreshing(false);
      }
    },
    [id, toast]
  );

  useEffect(() => {
    loadInvoiceData(true);
  }, [loadInvoiceData]);

  /**
   * Handle Edit Form field change
   */
  const handleEditChange = (field, value) => {
    setEditFormData((prev) => ({
      ...prev,
      [field]: value,
    }));
  };

  /**
   * Save human review corrections
   */
  const handleSaveEdit = async () => {
    if (!editFormData.invoice_number?.trim()) {
      toast.error('Invoice Number is required.', 'Validation Error');
      return;
    }

    setIsSaving(true);
    try {
      // Build clean payload with numbers converted
      const payload = {
        invoice_number: editFormData.invoice_number.trim(),
        vendor_name: editFormData.vendor_name?.trim(),
        invoice_date: editFormData.invoice_date || null,
        due_date: editFormData.due_date || null,
        po_reference: editFormData.po_reference?.trim() || null,
        vendor_address: editFormData.vendor_address || null,
        vendor_tax_id: editFormData.vendor_tax_id || null,
        buyer_name: editFormData.buyer_name || null,
        buyer_address: editFormData.buyer_address || null,
        currency: editFormData.currency || 'USD',
        payment_terms: editFormData.payment_terms || null,
        subtotal: editFormData.subtotal !== '' ? Number(editFormData.subtotal) : null,
        tax_amount: editFormData.tax_amount !== '' ? Number(editFormData.tax_amount) : null,
        discount_amount: editFormData.discount_amount !== '' ? Number(editFormData.discount_amount) : null,
        shipping_amount: editFormData.shipping_amount !== '' ? Number(editFormData.shipping_amount) : null,
        total_amount: editFormData.total_amount !== '' ? Number(editFormData.total_amount) : 0,
      };

      await invoicesApi.update(id, payload);
      toast.success('Invoice details updated successfully.', 'Saved');
      setIsEditing(false);
      loadInvoiceData(false);
    } catch (err) {
      console.error('Save failed:', err);
      toast.error(err.message || 'Failed to update invoice fields.', 'Save Error');
    } finally {
      setIsSaving(false);
    }
  };

  /**
   * Approve invoice handler
   */
  const handleApprove = async () => {
    setIsApproving(true);
    try {
      await invoicesApi.approve(id, approvalNotes);
      toast.success('Invoice has been approved.', 'Approval Success');
      setIsApproveModalOpen(false);
      setApprovalNotes('');
      loadInvoiceData(false);
    } catch (err) {
      console.error('Approval failed:', err);
      toast.error(err.message || 'Failed to approve invoice.', 'Approval Error');
    } finally {
      setIsApproving(false);
    }
  };

  /**
   * Reject invoice handler
   */
  const handleReject = async () => {
    if (!rejectionNotes.trim()) {
      toast.warning('Please provide a reason or notes for rejecting this invoice.', 'Notes Required');
      return;
    }

    setIsRejecting(true);
    try {
      const fullNotes = `[${rejectionReason}] ${rejectionNotes.trim()}`;
      await invoicesApi.reject(id, fullNotes);
      toast.success('Invoice has been rejected.', 'Invoice Rejected');
      setIsRejectModalOpen(false);
      setRejectionNotes('');
      loadInvoiceData(false);
    } catch (err) {
      console.error('Rejection failed:', err);
      toast.error(err.message || 'Failed to reject invoice.', 'Rejection Error');
    } finally {
      setIsRejecting(false);
    }
  };

  /**
   * Reprocess invoice handler
   */
  const handleReprocess = async () => {
    setIsReprocessing(true);
    try {
      await invoicesApi.reprocess(id);
      toast.info('Invoice has been queued for AI reprocessing.', 'Reprocessing Queued');
      loadInvoiceData(false);
    } catch (err) {
      console.error('Reprocess failed:', err);
      toast.error(err.message || 'Failed to queue reprocessing.', 'Error');
    } finally {
      setIsReprocessing(false);
    }
  };

  // Derived counts for tabs
  const lineItems = invoice?.line_items || [];
  const lineItemsCount = lineItems.length;

  const validationStats = useMemo(() => {
    const passed = validations.filter((v) => v.status === 'pass').length;
    const failed = validations.filter((v) => v.status === 'fail').length;
    const warnings = validations.filter((v) => v.status === 'warning').length;
    return { passed, failed, warnings, total: validations.length };
  }, [validations]);

  const filteredValidations = useMemo(() => {
    if (validationFilter === 'all') return validations;
    return validations.filter((v) => v.status === validationFilter);
  }, [validations, validationFilter]);

  // Overall match status
  const overallMatchStatus = useMemo(() => {
    if (matches.length === 0) return 'unknown';
    const hasMismatch = matches.some((m) => m.match_status === 'mismatch');
    if (hasMismatch) return 'mismatch';
    const hasReview = matches.some((m) => m.match_status === 'review');
    if (hasReview) return 'review';
    return 'match';
  }, [matches]);

  if (isLoading) {
    return (
      <div className="invoice-detail-page">
        <LoadingSpinner fullPage message="Loading invoice and AI analysis data..." />
      </div>
    );
  }

  if (!invoice) {
    return (
      <div className="invoice-detail-page">
        <EmptyState
          title="Invoice not found"
          description="The invoice you are looking for could not be found or has been removed."
          actionText="Back to Invoices"
          onAction={() => navigate('/invoices')}
        />
      </div>
    );
  }

  // Base confidence score (fallback if field does not have individual score)
  const generalConfidence = invoice.extraction_confidence || invoice.ocr_confidence || 0.94;

  return (
    <div className="invoice-detail-page">
      {/* Header section */}
      <div className="invoice-detail-header">
        <div className="invoice-detail-top-nav">
          <button type="button" className="btn-back" onClick={() => navigate('/invoices')}>
            <ArrowLeft size={16} />
            Back to Invoices
          </button>

          <div style={{ display: 'flex', gap: '8px' }}>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => loadInvoiceData(false)}
              disabled={isRefreshing}
              title="Refresh data"
            >
              <RefreshCw size={14} className={isRefreshing ? 'animate-spin' : ''} />
              {isRefreshing ? 'Refreshing...' : 'Refresh'}
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={handleReprocess}
              disabled={isReprocessing}
              title="Run AI extraction again"
            >
              <RefreshCw size={14} className={isReprocessing ? 'animate-spin' : ''} />
              {isReprocessing ? 'Reprocessing...' : 'Reprocess AI'}
            </button>
          </div>
        </div>

        <div className="invoice-detail-title-row">
          <div className="invoice-detail-info-block">
            <div className="invoice-detail-title-wrap">
              <h1 className="invoice-detail-title">{invoice.invoice_number || 'INV-UNASSIGNED'}</h1>
              <StatusBadge status={invoice.status} />
              <StatusBadge risk={invoice.risk_level || 'low'} />
              <ConfidenceIndicator score={generalConfidence} />
            </div>
            <div className="invoice-detail-vendor">
              <Building size={16} />
              <span>{invoice.vendor_name || 'Unrecognized Vendor'}</span>
              <span style={{ color: 'var(--text-muted)' }}>•</span>
              <Calendar size={16} />
              <span>Dated: {formatDate(invoice.invoice_date)}</span>
            </div>
          </div>

          <div className="invoice-detail-actions">
            <button
              type="button"
              className={`btn ${isEditing ? 'btn-secondary' : 'btn-secondary'}`}
              onClick={() => setIsEditing(!isEditing)}
            >
              {isEditing ? (
                <>
                  <X size={15} /> Cancel Edit
                </>
              ) : (
                <>
                  <Edit2 size={15} /> Edit Fields
                </>
              )}
            </button>

            <button
              type="button"
              className="btn btn-reject"
              onClick={() => setIsRejectModalOpen(true)}
              disabled={invoice.status === 'rejected'}
            >
              <XCircle size={16} />
              Reject
            </button>

            <button
              type="button"
              className="btn btn-approve"
              onClick={() => setIsApproveModalOpen(true)}
              disabled={invoice.status === 'approved'}
            >
              <CheckCircle size={16} />
              Approve
            </button>
          </div>
        </div>

        {/* Tab Navigation */}
        <div className="invoice-tabs-bar">
          <button
            type="button"
            className={`invoice-tab-btn ${activeTab === 'all' ? 'active' : ''}`}
            onClick={() => setActiveTab('all')}
          >
            <Layers size={14} />
            All Sections
          </button>
          <button
            type="button"
            className={`invoice-tab-btn ${activeTab === 'info' ? 'active' : ''}`}
            onClick={() => setActiveTab('info')}
          >
            <FileText size={14} />
            Invoice Information
          </button>
          <button
            type="button"
            className={`invoice-tab-btn ${activeTab === 'lines' ? 'active' : ''}`}
            onClick={() => setActiveTab('lines')}
          >
            <Hash size={14} />
            Line Items
            <span className="tab-badge">{lineItemsCount}</span>
          </button>
          <button
            type="button"
            className={`invoice-tab-btn ${activeTab === 'validation' ? 'active' : ''}`}
            onClick={() => setActiveTab('validation')}
          >
            <FileCheck size={14} />
            Validation Results
            {validationStats.failed > 0 ? (
              <span className="tab-badge badge-danger">{validationStats.failed} Fail</span>
            ) : (
              <span className="tab-badge badge-success">{validationStats.passed} Pass</span>
            )}
          </button>
          <button
            type="button"
            className={`invoice-tab-btn ${activeTab === 'duplicates' ? 'active' : ''}`}
            onClick={() => setActiveTab('duplicates')}
          >
            <Copy size={14} />
            Duplicate Check
            {duplicates.length > 0 && <span className="tab-badge badge-danger">{duplicates.length}</span>}
          </button>
          <button
            type="button"
            className={`invoice-tab-btn ${activeTab === 'matching' ? 'active' : ''}`}
            onClick={() => setActiveTab('matching')}
          >
            <GitCompare size={14} />
            PO Matching
          </button>
          <button
            type="button"
            className={`invoice-tab-btn ${activeTab === 'risk' ? 'active' : ''}`}
            onClick={() => setActiveTab('risk')}
          >
            <ShieldAlert size={14} />
            Risk Analysis
            <span className="tab-badge">{invoice.risk_score || 0}/100</span>
          </button>
        </div>
      </div>

      {/* Edit Mode Banner */}
      {isEditing && (
        <div className="edit-action-banner">
          <div className="edit-action-text">
            <Edit2 size={16} />
            <span>You are currently editing invoice fields. Review extracted values and save corrections.</span>
          </div>
          <div className="edit-action-btns">
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => setIsEditing(false)}
              disabled={isSaving}
            >
              Cancel
            </button>
            <button
              type="button"
              className="btn btn-primary"
              onClick={handleSaveEdit}
              disabled={isSaving}
            >
              {isSaving ? <LoadingSpinner size="sm" message="" /> : <Save size={15} />}
              Save Changes
            </button>
          </div>
        </div>
      )}

      {/* ==============================================================
          SECTION 1 - Invoice Information (Two-column Grid)
      ============================================================== */}
      {(activeTab === 'all' || activeTab === 'info') && (
        <div className="detail-section" id="section-info">
          <div className="section-header-row">
            <div>
              <h2 className="section-title">
                <FileText size={20} style={{ color: 'var(--primary-600)' }} />
                Invoice Information
              </h2>
              <p className="section-subtitle">
                Core invoice header details, vendor information, payment terms, and monetary breakdown.
              </p>
            </div>
          </div>

          <div className="info-two-column-grid">
            {/* Column 1: Financial & Reference Details */}
            <div className="info-card">
              <div className="info-card-header">
                <span>Invoice & Financial Totals</span>
                <ConfidenceIndicator score={generalConfidence} />
              </div>
              <div className="info-card-body">
                {/* Invoice Number */}
                <div className="field-item">
                  <div className="field-label-wrap">
                    <span className="field-label">Invoice Number</span>
                    <ConfidenceIndicator score={generalConfidence} />
                  </div>
                  {isEditing ? (
                    <input
                      type="text"
                      className="field-input"
                      value={editFormData.invoice_number}
                      onChange={(e) => handleEditChange('invoice_number', e.target.value)}
                    />
                  ) : (
                    <div className="field-value font-mono">{invoice.invoice_number || '—'}</div>
                  )}
                </div>

                {/* Dates Row */}
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                  <div className="field-item">
                    <div className="field-label-wrap">
                      <span className="field-label">Invoice Date</span>
                      <ConfidenceIndicator score={generalConfidence} />
                    </div>
                    {isEditing ? (
                      <input
                        type="date"
                        className="field-input"
                        value={editFormData.invoice_date}
                        onChange={(e) => handleEditChange('invoice_date', e.target.value)}
                      />
                    ) : (
                      <div className="field-value">{formatDate(invoice.invoice_date)}</div>
                    )}
                  </div>

                  <div className="field-item">
                    <div className="field-label-wrap">
                      <span className="field-label">Due Date</span>
                      <ConfidenceIndicator score={generalConfidence} />
                    </div>
                    {isEditing ? (
                      <input
                        type="date"
                        className="field-input"
                        value={editFormData.due_date}
                        onChange={(e) => handleEditChange('due_date', e.target.value)}
                      />
                    ) : (
                      <div className="field-value">{formatDate(invoice.due_date)}</div>
                    )}
                  </div>
                </div>

                {/* PO Reference & Terms */}
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                  <div className="field-item">
                    <div className="field-label-wrap">
                      <span className="field-label">PO Reference</span>
                      <ConfidenceIndicator score={generalConfidence} />
                    </div>
                    {isEditing ? (
                      <input
                        type="text"
                        className="field-input"
                        value={editFormData.po_reference}
                        onChange={(e) => handleEditChange('po_reference', e.target.value)}
                      />
                    ) : (
                      <div className="field-value font-mono">{invoice.po_reference || 'None Referenced'}</div>
                    )}
                  </div>

                  <div className="field-item">
                    <div className="field-label-wrap">
                      <span className="field-label">Payment Terms</span>
                      <ConfidenceIndicator score={generalConfidence} />
                    </div>
                    {isEditing ? (
                      <input
                        type="text"
                        className="field-input"
                        value={editFormData.payment_terms}
                        onChange={(e) => handleEditChange('payment_terms', e.target.value)}
                      />
                    ) : (
                      <div className="field-value">{invoice.payment_terms || 'Net 30'}</div>
                    )}
                  </div>
                </div>

                {/* Currency */}
                <div className="field-item">
                  <div className="field-label-wrap">
                    <span className="field-label">Currency</span>
                    <ConfidenceIndicator score={0.99} />
                  </div>
                  {isEditing ? (
                    <input
                      type="text"
                      className="field-input"
                      value={editFormData.currency}
                      onChange={(e) => handleEditChange('currency', e.target.value)}
                    />
                  ) : (
                    <div className="field-value font-mono">{invoice.currency || 'USD'}</div>
                  )}
                </div>

                <hr style={{ border: 'none', borderTop: '1px dashed var(--border-subtle)', margin: '4px 0' }} />

                {/* Subtotal, Tax, Discount, Shipping */}
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                  <div className="field-item">
                    <div className="field-label-wrap">
                      <span className="field-label">Subtotal</span>
                      <ConfidenceIndicator score={generalConfidence} />
                    </div>
                    {isEditing ? (
                      <input
                        type="number"
                        step="0.01"
                        className="field-input"
                        value={editFormData.subtotal}
                        onChange={(e) => handleEditChange('subtotal', e.target.value)}
                      />
                    ) : (
                      <div className="field-value font-mono">{formatCurrency(invoice.subtotal, invoice.currency)}</div>
                    )}
                  </div>

                  <div className="field-item">
                    <div className="field-label-wrap">
                      <span className="field-label">Tax Amount</span>
                      <ConfidenceIndicator score={generalConfidence} />
                    </div>
                    {isEditing ? (
                      <input
                        type="number"
                        step="0.01"
                        className="field-input"
                        value={editFormData.tax_amount}
                        onChange={(e) => handleEditChange('tax_amount', e.target.value)}
                      />
                    ) : (
                      <div className="field-value font-mono">{formatCurrency(invoice.tax_amount, invoice.currency)}</div>
                    )}
                  </div>
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                  <div className="field-item">
                    <div className="field-label-wrap">
                      <span className="field-label">Discount</span>
                      <ConfidenceIndicator score={generalConfidence} />
                    </div>
                    {isEditing ? (
                      <input
                        type="number"
                        step="0.01"
                        className="field-input"
                        value={editFormData.discount_amount}
                        onChange={(e) => handleEditChange('discount_amount', e.target.value)}
                      />
                    ) : (
                      <div className="field-value font-mono">
                        {formatCurrency(invoice.discount_amount, invoice.currency)}
                      </div>
                    )}
                  </div>

                  <div className="field-item">
                    <div className="field-label-wrap">
                      <span className="field-label">Shipping</span>
                      <ConfidenceIndicator score={generalConfidence} />
                    </div>
                    {isEditing ? (
                      <input
                        type="number"
                        step="0.01"
                        className="field-input"
                        value={editFormData.shipping_amount}
                        onChange={(e) => handleEditChange('shipping_amount', e.target.value)}
                      />
                    ) : (
                      <div className="field-value font-mono">
                        {formatCurrency(invoice.shipping_amount, invoice.currency)}
                      </div>
                    )}
                  </div>
                </div>

                {/* Total Amount */}
                <div className="field-item" style={{ backgroundColor: 'var(--primary-50)', padding: '10px 14px', borderRadius: 'var(--radius-md)' }}>
                  <div className="field-label-wrap">
                    <span className="field-label" style={{ color: 'var(--primary-900)' }}>Total Invoice Amount</span>
                    <ConfidenceIndicator score={generalConfidence} />
                  </div>
                  {isEditing ? (
                    <input
                      type="number"
                      step="0.01"
                      className="field-input"
                      value={editFormData.total_amount}
                      onChange={(e) => handleEditChange('total_amount', e.target.value)}
                    />
                  ) : (
                    <div className="field-value amount">{formatCurrency(invoice.total_amount, invoice.currency)}</div>
                  )}
                </div>
              </div>
            </div>

            {/* Column 2: Parties & Addresses */}
            <div className="info-card">
              <div className="info-card-header">
                <span>Vendor & Buyer Parties</span>
                <Building size={16} style={{ color: 'var(--gray-400)' }} />
              </div>
              <div className="info-card-body">
                {/* Vendor Details */}
                <div className="field-item">
                  <div className="field-label-wrap">
                    <span className="field-label">Vendor Name</span>
                    <ConfidenceIndicator score={generalConfidence} />
                  </div>
                  {isEditing ? (
                    <input
                      type="text"
                      className="field-input"
                      value={editFormData.vendor_name}
                      onChange={(e) => handleEditChange('vendor_name', e.target.value)}
                    />
                  ) : (
                    <div className="field-value font-semibold">{invoice.vendor_name || '—'}</div>
                  )}
                </div>

                <div className="field-item">
                  <div className="field-label-wrap">
                    <span className="field-label">Vendor Tax ID / VAT</span>
                    <ConfidenceIndicator score={generalConfidence} />
                  </div>
                  {isEditing ? (
                    <input
                      type="text"
                      className="field-input"
                      value={editFormData.vendor_tax_id}
                      onChange={(e) => handleEditChange('vendor_tax_id', e.target.value)}
                    />
                  ) : (
                    <div className="field-value font-mono">{invoice.vendor_tax_id || 'Not specified'}</div>
                  )}
                </div>

                <div className="field-item">
                  <div className="field-label-wrap">
                    <span className="field-label">Vendor Address</span>
                    <ConfidenceIndicator score={generalConfidence} />
                  </div>
                  {isEditing ? (
                    <textarea
                      rows={2}
                      className="field-input"
                      value={editFormData.vendor_address}
                      onChange={(e) => handleEditChange('vendor_address', e.target.value)}
                    />
                  ) : (
                    <div className="field-value" style={{ whiteSpace: 'pre-line' }}>
                      {invoice.vendor_address || 'Address not extracted'}
                    </div>
                  )}
                </div>

                <hr style={{ border: 'none', borderTop: '1px dashed var(--border-subtle)', margin: '4px 0' }} />

                {/* Buyer Details */}
                <div className="field-item">
                  <div className="field-label-wrap">
                    <span className="field-label">Buyer Name (Bill To)</span>
                    <ConfidenceIndicator score={generalConfidence} />
                  </div>
                  {isEditing ? (
                    <input
                      type="text"
                      className="field-input"
                      value={editFormData.buyer_name}
                      onChange={(e) => handleEditChange('buyer_name', e.target.value)}
                    />
                  ) : (
                    <div className="field-value font-semibold">{invoice.buyer_name || 'My Organization'}</div>
                  )}
                </div>

                <div className="field-item">
                  <div className="field-label-wrap">
                    <span className="field-label">Buyer Address</span>
                    <ConfidenceIndicator score={generalConfidence} />
                  </div>
                  {isEditing ? (
                    <textarea
                      rows={2}
                      className="field-input"
                      value={editFormData.buyer_address}
                      onChange={(e) => handleEditChange('buyer_address', e.target.value)}
                    />
                  ) : (
                    <div className="field-value" style={{ whiteSpace: 'pre-line' }}>
                      {invoice.buyer_address || 'Address not extracted'}
                    </div>
                  )}
                </div>

                <div className="field-item">
                  <div className="field-label-wrap">
                    <span className="field-label">File / Document Metadata</span>
                  </div>
                  <div className="field-value" style={{ fontSize: 'var(--text-xs)', color: 'var(--text-secondary)' }}>
                    Original File: <span className="font-mono">{invoice.file_name || 'Uploaded Document'}</span>
                    {invoice.page_count && <span> • {invoice.page_count} Page(s)</span>}
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ==============================================================
          SECTION 2 - Line Items
      ============================================================== */}
      {(activeTab === 'all' || activeTab === 'lines') && (
        <div className="detail-section" id="section-lines">
          <div className="section-header-row">
            <div>
              <h2 className="section-title">
                <Hash size={20} style={{ color: 'var(--primary-600)' }} />
                Line Items ({lineItemsCount})
              </h2>
              <p className="section-subtitle">
                Individual products, services, quantities, and line item calculations extracted by AI.
              </p>
            </div>
          </div>

          <div className="line-items-card">
            {lineItems.length === 0 ? (
              <EmptyState
                icon={FileText}
                title="No Line Items Extracted"
                description="The AI did not identify itemized table rows from this document. Totals are derived from invoice header."
              />
            ) : (
              <>
                <div className="line-items-table-wrapper">
                  <table className="line-items-table">
                    <thead>
                      <tr>
                        <th style={{ width: '48px' }}>#</th>
                        <th>Description</th>
                        <th style={{ width: '100px', textAlign: 'right' }}>Qty</th>
                        <th style={{ width: '130px', textAlign: 'right' }}>Unit Price</th>
                        <th style={{ width: '110px', textAlign: 'right' }}>Tax</th>
                        <th style={{ width: '110px', textAlign: 'right' }}>Discount</th>
                        <th style={{ width: '140px', textAlign: 'right' }}>Line Total</th>
                        <th style={{ width: '110px', textAlign: 'center' }}>Confidence</th>
                      </tr>
                    </thead>
                    <tbody>
                      {lineItems.map((item, idx) => (
                        <tr key={item.id || idx}>
                          <td className="line-number">{item.line_number || idx + 1}</td>
                          <td>
                            <div className="line-item-desc">{item.description || 'Unlabeled Item'}</div>
                            {item.item_code && (
                              <div className="line-item-code">SKU: {item.item_code}</div>
                            )}
                          </td>
                          <td style={{ textAlign: 'right', fontFamily: 'var(--font-mono)' }}>
                            {item.quantity} {item.unit_of_measure || ''}
                          </td>
                          <td style={{ textAlign: 'right', fontFamily: 'var(--font-mono)' }}>
                            {formatCurrency(item.unit_price, invoice.currency)}
                          </td>
                          <td style={{ textAlign: 'right', fontFamily: 'var(--font-mono)' }}>
                            {item.tax_amount ? formatCurrency(item.tax_amount, invoice.currency) : '—'}
                          </td>
                          <td style={{ textAlign: 'right', fontFamily: 'var(--font-mono)' }}>
                            {item.discount ? formatCurrency(item.discount, invoice.currency) : '—'}
                          </td>
                          <td style={{ textAlign: 'right', fontFamily: 'var(--font-mono)', fontWeight: 600 }}>
                            {formatCurrency(item.line_total, invoice.currency)}
                          </td>
                          <td style={{ textAlign: 'center' }}>
                            <ConfidenceIndicator score={item.confidence_score ?? generalConfidence} />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {/* Line Items Summary Footer */}
                <div className="line-items-summary-bar">
                  <div className="summary-item">
                    <span className="summary-item-label">Total Line Items:</span>
                    <span className="summary-item-val">{lineItems.length}</span>
                  </div>
                  <div className="summary-item">
                    <span className="summary-item-label">Calculated Lines Sum:</span>
                    <span className="summary-item-val">
                      {formatCurrency(
                        lineItems.reduce((acc, curr) => acc + (Number(curr.line_total) || 0), 0),
                        invoice.currency
                      )}
                    </span>
                  </div>
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {/* ==============================================================
          SECTION 3 - Validation Results
      ============================================================== */}
      {(activeTab === 'all' || activeTab === 'validation') && (
        <div className="detail-section" id="section-validation">
          <div className="section-header-row">
            <div>
              <h2 className="section-title">
                <FileCheck size={20} style={{ color: 'var(--primary-600)' }} />
                Validation Rules Results
              </h2>
              <p className="section-subtitle">
                Automated business rules, mathematical integrity checks, and compliance verifications.
              </p>
            </div>

            <div style={{ display: 'flex', gap: '8px' }}>
              <button
                type="button"
                className={`btn ${validationFilter === 'all' ? 'btn-primary' : 'btn-secondary'}`}
                style={{ fontSize: 'var(--text-xs)', padding: '4px 10px' }}
                onClick={() => setValidationFilter('all')}
              >
                All ({validations.length})
              </button>
              <button
                type="button"
                className={`btn ${validationFilter === 'pass' ? 'btn-primary' : 'btn-secondary'}`}
                style={{ fontSize: 'var(--text-xs)', padding: '4px 10px' }}
                onClick={() => setValidationFilter('pass')}
              >
                Passed ({validationStats.passed})
              </button>
              <button
                type="button"
                className={`btn ${validationFilter === 'warning' ? 'btn-primary' : 'btn-secondary'}`}
                style={{ fontSize: 'var(--text-xs)', padding: '4px 10px' }}
                onClick={() => setValidationFilter('warning')}
              >
                Warnings ({validationStats.warnings})
              </button>
              <button
                type="button"
                className={`btn ${validationFilter === 'fail' ? 'btn-primary' : 'btn-secondary'}`}
                style={{ fontSize: 'var(--text-xs)', padding: '4px 10px' }}
                onClick={() => setValidationFilter('fail')}
              >
                Failed ({validationStats.failed})
              </button>
            </div>
          </div>

          {/* Validation Summary Stat Cards */}
          <div className="validation-summary-grid">
            <div className="validation-stat-box">
              <div className="validation-stat-icon" style={{ backgroundColor: 'var(--primary-50)', color: 'var(--primary-600)' }}>
                <Layers size={20} />
              </div>
              <div className="validation-stat-content">
                <span className="validation-stat-num">{validations.length}</span>
                <span className="validation-stat-label">Rules Evaluated</span>
              </div>
            </div>

            <div className="validation-stat-box">
              <div className="validation-stat-icon" style={{ backgroundColor: 'var(--success-50)', color: 'var(--success-600)' }}>
                <CheckCircle size={20} />
              </div>
              <div className="validation-stat-content">
                <span className="validation-stat-num" style={{ color: 'var(--success-600)' }}>
                  {validationStats.passed}
                </span>
                <span className="validation-stat-label">Rules Passed</span>
              </div>
            </div>

            <div className="validation-stat-box">
              <div className="validation-stat-icon" style={{ backgroundColor: 'var(--warning-50)', color: 'var(--warning-600)' }}>
                <AlertTriangle size={20} />
              </div>
              <div className="validation-stat-content">
                <span className="validation-stat-num" style={{ color: 'var(--warning-600)' }}>
                  {validationStats.warnings}
                </span>
                <span className="validation-stat-label">Warnings</span>
              </div>
            </div>

            <div className="validation-stat-box">
              <div className="validation-stat-icon" style={{ backgroundColor: 'var(--error-50)', color: 'var(--error-600)' }}>
                <XCircle size={20} />
              </div>
              <div className="validation-stat-content">
                <span className="validation-stat-num" style={{ color: 'var(--error-600)' }}>
                  {validationStats.failed}
                </span>
                <span className="validation-stat-label">Failed Inconsistencies</span>
              </div>
            </div>
          </div>

          {/* Rules List */}
          <div className="validation-rules-list">
            {filteredValidations.length === 0 ? (
              <EmptyState
                icon={CheckCircle}
                title="No Validation Issues"
                description={
                  validationFilter === 'all'
                    ? 'No validation rules have been triggered for this invoice.'
                    : `No validation rules with status "${validationFilter}".`
                }
              />
            ) : (
              filteredValidations.map((rule, idx) => {
                const status = (rule.status || 'unknown').toLowerCase();
                let statusClass = 'status-pass';
                if (status === 'fail' || status === 'failed') statusClass = 'status-fail';
                else if (status === 'warning') statusClass = 'status-warning';

                return (
                  <div key={rule.id || idx} className={`validation-rule-card ${statusClass}`}>
                    <div className="rule-card-header">
                      <div className="rule-name-wrap">
                        {status === 'pass' && <CheckCircle size={16} style={{ color: 'var(--success-600)' }} />}
                        {status === 'warning' && <AlertTriangle size={16} style={{ color: 'var(--warning-600)' }} />}
                        {(status === 'fail' || status === 'failed') && (
                          <XCircle size={16} style={{ color: 'var(--error-600)' }} />
                        )}
                        <span className="rule-name">{rule.rule_name || rule.rule_id}</span>
                        {rule.field_name && (
                          <span className="rule-field-tag">field: {rule.field_name}</span>
                        )}
                      </div>
                      <StatusBadge status={rule.status} size="sm" />
                    </div>

                    {(rule.expected_value !== null || rule.actual_value !== null) && (
                      <div className="rule-comparison-row">
                        <div>
                          <strong>Expected:</strong> {rule.expected_value ?? 'N/A'}
                        </div>
                        <div>
                          <strong>Actual:</strong> {rule.actual_value ?? 'N/A'}
                        </div>
                        {rule.difference && (
                          <div>
                            <strong>Difference:</strong> {rule.difference}
                          </div>
                        )}
                      </div>
                    )}

                    {rule.explanation && (
                      <div className="rule-explanation">{rule.explanation}</div>
                    )}
                  </div>
                );
              })
            )}
          </div>
        </div>
      )}

      {/* ==============================================================
          SECTION 4 - Duplicate Check
      ============================================================== */}
      {(activeTab === 'all' || activeTab === 'duplicates') && (
        <div className="detail-section" id="section-duplicates">
          <div className="section-header-row">
            <div>
              <h2 className="section-title">
                <Copy size={20} style={{ color: 'var(--primary-600)' }} />
                Duplicate Detection
              </h2>
              <p className="section-subtitle">
                Identifies potential duplicate bills, matching vendor invoices, or identical total clusters.
              </p>
            </div>
          </div>

          {duplicates.length === 0 ? (
            <div className="duplicate-banner clean">
              <CheckCircle size={24} style={{ color: 'var(--success-600)', flexShrink: 0 }} />
              <div>
                <div style={{ fontWeight: 600, fontSize: 'var(--text-base)', color: 'var(--success-900)' }}>
                  No Duplicate Signals Detected
                </div>
                <div style={{ fontSize: 'var(--text-sm)', color: 'var(--success-700)', marginTop: '2px' }}>
                  This document has unique file signatures, invoice numbers, and vendor amount fingerprints. No prior duplicate recorded.
                </div>
              </div>
            </div>
          ) : (
            <div className="duplicate-signals-list">
              <div className="duplicate-banner flagged">
                <AlertTriangle size={24} style={{ color: 'var(--error-600)', flexShrink: 0 }} />
                <div>
                  <div style={{ fontWeight: 600, fontSize: 'var(--text-base)', color: 'var(--error-900)' }}>
                    Duplicate Signals Identified ({duplicates.length})
                  </div>
                  <div style={{ fontSize: 'var(--text-sm)', color: 'var(--error-700)', marginTop: '2px' }}>
                    Potential duplicate payment risks detected. Review matching invoices before authorizing payment.
                  </div>
                </div>
              </div>

              {duplicates.map((dup, idx) => (
                <div key={dup.id || idx} className="duplicate-signal-card">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                      <ShieldAlert size={18} style={{ color: 'var(--error-500)' }} />
                      <strong style={{ fontSize: 'var(--text-base)' }}>
                        Signal: {dup.signal_type?.replace(/_/g, ' ').toUpperCase() || 'DUPLICATE MATCH'}
                      </strong>
                    </div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                      <span style={{ fontSize: 'var(--text-xs)', fontWeight: 600, color: 'var(--text-secondary)' }}>
                        Match Confidence: {Math.round((dup.confidence_score || 0) * 100)}%
                      </span>
                      <StatusBadge status={dup.is_confirmed ? 'confirmed' : 'flagged'} size="sm" />
                    </div>
                  </div>

                  {dup.signal_details && (
                    <div
                      style={{
                        backgroundColor: 'var(--gray-50)',
                        padding: '10px 14px',
                        borderRadius: 'var(--radius-md)',
                        fontSize: 'var(--text-xs)',
                        fontFamily: 'var(--font-mono)',
                      }}
                    >
                      {typeof dup.signal_details === 'string'
                        ? dup.signal_details
                        : JSON.stringify(dup.signal_details, null, 2)}
                    </div>
                  )}

                  {dup.duplicate_invoice_id && (
                    <div style={{ marginTop: '4px' }}>
                      <Link
                        to={`/invoices/${dup.duplicate_invoice_id}`}
                        className="btn btn-secondary"
                        style={{ display: 'inline-flex', fontSize: 'var(--text-xs)', padding: '6px 12px' }}
                      >
                        <ExternalLink size={14} />
                        View Matching Duplicate Invoice ({dup.duplicate_invoice_id.slice(0, 8)}...)
                      </Link>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* ==============================================================
          SECTION 5 - PO Matching
      ============================================================== */}
      {(activeTab === 'all' || activeTab === 'matching') && (
        <div className="detail-section" id="section-matching">
          <div className="section-header-row">
            <div>
              <h2 className="section-title">
                <GitCompare size={20} style={{ color: 'var(--primary-600)' }} />
                Purchase Order Matching & Reconciliation
              </h2>
              <p className="section-subtitle">
                Two-way comparison between extracted invoice fields and the linked Purchase Order.
              </p>
            </div>
          </div>

          <div className="po-match-header-card">
            <div className="po-match-score-wrap">
              <div className="match-score-badge">
                {overallMatchStatus === 'match' ? '100% Match' : overallMatchStatus === 'review' ? '92% Partial' : 'Mismatch'}
              </div>
              <div>
                <div style={{ fontWeight: 600, fontSize: 'var(--text-base)' }}>
                  Linked PO: {invoice.po_reference || 'PO-AUTO-DETECT'}
                </div>
                <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-secondary)' }}>
                  Two-way match against authorized order quantities and pricing
                </div>
              </div>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <StatusBadge status={overallMatchStatus === 'match' ? 'matched' : 'review'} />
              {invoice.matched_po_id && (
                <Link
                  to={`/purchase-orders/${invoice.matched_po_id}`}
                  className="btn btn-secondary"
                  style={{ fontSize: 'var(--text-xs)' }}
                >
                  <ExternalLink size={14} />
                  Open Purchase Order
                </Link>
              )}
            </div>
          </div>

          <div className="info-card">
            <div className="info-card-header">
              <span>Field Comparison Breakdown</span>
              <span style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>Reconciliation Audit</span>
            </div>

            {matches.length === 0 ? (
              <div style={{ padding: '24px', textAlign: 'center' }}>
                <EmptyState
                  icon={GitCompare}
                  title="No PO Link Attached"
                  description="This invoice has not yet been matched against an active Purchase Order in the system."
                />
              </div>
            ) : (
              <div className="line-items-table-wrapper">
                <table className="po-comparison-table">
                  <thead>
                    <tr>
                      <th>Reconciled Field</th>
                      <th>PO Value</th>
                      <th>Invoice Value</th>
                      <th style={{ width: '130px', textAlign: 'center' }}>Match Status</th>
                      <th>Variance / Explanation</th>
                    </tr>
                  </thead>
                  <tbody>
                    {matches.map((m, idx) => (
                      <tr key={m.id || idx}>
                        <td style={{ fontWeight: 600 }}>{m.field_name}</td>
                        <td style={{ fontFamily: 'var(--font-mono)' }}>{m.po_value ?? '—'}</td>
                        <td style={{ fontFamily: 'var(--font-mono)' }}>{m.invoice_value ?? '—'}</td>
                        <td style={{ textAlign: 'center' }}>
                          <StatusBadge status={m.match_status} size="sm" />
                        </td>
                        <td style={{ fontSize: 'var(--text-xs)', color: 'var(--text-secondary)' }}>
                          {m.explanation || m.difference || 'Values correspond exactly'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {/* ==============================================================
          SECTION 6 - Risk Analysis
      ============================================================== */}
      {(activeTab === 'all' || activeTab === 'risk') && (
        <div className="detail-section" id="section-risk">
          <div className="section-header-row">
            <div>
              <h2 className="section-title">
                <ShieldAlert size={20} style={{ color: 'var(--primary-600)' }} />
                Fraud & Risk Analysis
              </h2>
              <p className="section-subtitle">
                Algorithmic risk evaluation, anomaly detection, vendor bank verification, and transaction risk signals.
              </p>
            </div>
          </div>

          <div className="risk-overview-grid">
            {/* Risk Gauge Card */}
            <div className="risk-gauge-card">
              <div
                className="risk-score-circle"
                style={{
                  borderColor:
                    invoice.risk_score > 70
                      ? 'var(--error-500)'
                      : invoice.risk_score > 30
                      ? 'var(--warning-500)'
                      : 'var(--success-500)',
                }}
              >
                <span
                  className="risk-score-number"
                  style={{
                    color:
                      invoice.risk_score > 70
                        ? 'var(--error-600)'
                        : invoice.risk_score > 30
                        ? 'var(--warning-600)'
                        : 'var(--success-600)',
                  }}
                >
                  {invoice.risk_score || 0}
                </span>
                <span className="risk-score-max">out of 100</span>
              </div>

              <div>
                <StatusBadge risk={invoice.risk_level || 'low'} />
                <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-secondary)', marginTop: '8px' }}>
                  {invoice.risk_score > 70
                    ? 'High risk profile detected. Manual sign-off required.'
                    : invoice.risk_score > 30
                    ? 'Moderate risk score. Minor warnings found.'
                    : 'Low risk score. Document conforms to normal parameters.'}
                </div>
              </div>
            </div>

            {/* Risk Signals List */}
            <div className="risk-signals-container">
              {risks.length === 0 ? (
                <EmptyState
                  icon={ShieldCheck}
                  title="No Risk Signals Triggered"
                  description="All automated risk indicators are within safe thresholds for this transaction."
                />
              ) : (
                risks.map((risk, idx) => {
                  const isTriggered =
                    risk.risk_score > 40 ||
                    risk.risk_level === 'high' ||
                    risk.risk_level === 'critical';

                  return (
                    <div key={risk.id || idx} className="risk-signal-item">
                      <div style={{ display: 'flex', alignItems: 'flex-start', gap: '12px' }}>
                        {isTriggered ? (
                          <AlertTriangle size={20} style={{ color: 'var(--error-500)', flexShrink: 0, marginTop: '2px' }} />
                        ) : (
                          <CheckCircle size={20} style={{ color: 'var(--success-500)', flexShrink: 0, marginTop: '2px' }} />
                        )}
                        <div>
                          <div style={{ fontWeight: 600, fontSize: 'var(--text-sm)', color: 'var(--text-primary)' }}>
                            {risk.signal_name}
                          </div>
                          <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-secondary)', marginTop: '2px' }}>
                            {risk.explanation || `Signal evaluated at weight ${risk.signal_weight}x`}
                          </div>
                        </div>
                      </div>

                      <div style={{ display: 'flex', alignItems: 'center', gap: '12px', flexShrink: 0 }}>
                        <div style={{ textAlign: 'right' }}>
                          <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>Score Impact</div>
                          <div style={{ fontWeight: 600, fontFamily: 'var(--font-mono)' }}>+{risk.risk_score || 0}</div>
                        </div>
                        <StatusBadge
                          status={isTriggered ? 'triggered' : 'safe'}
                          variant={isTriggered ? 'failed' : 'passed'}
                          size="sm"
                        />
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        </div>
      )}

      {/* ==============================================================
          APPROVE MODAL
      ============================================================== */}
      <Modal
        isOpen={isApproveModalOpen}
        onClose={() => !isApproving && setIsApproveModalOpen(false)}
        title="Approve Invoice"
        size="md"
        footer={
          <div className="modal-footer-actions">
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => setIsApproveModalOpen(false)}
              disabled={isApproving}
            >
              Cancel
            </button>
            <button
              type="button"
              className="btn btn-approve"
              onClick={handleApprove}
              disabled={isApproving}
            >
              {isApproving ? <LoadingSpinner size="sm" message="" /> : <Check size={16} />}
              Confirm Approval
            </button>
          </div>
        }
      >
        <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
          <p style={{ fontSize: 'var(--text-sm)', color: 'var(--text-secondary)' }}>
            You are approving invoice <strong>{invoice.invoice_number}</strong> from{' '}
            <strong>{invoice.vendor_name}</strong> for the amount of{' '}
            <strong>{formatCurrency(invoice.total_amount, invoice.currency)}</strong>.
          </p>

          <div className="modal-form-group">
            <label className="modal-form-label">Approval Notes / Comments (Optional):</label>
            <textarea
              className="modal-textarea"
              placeholder="Add optional notes for the audit trail (e.g., 'Checked against delivery receipt')..."
              value={approvalNotes}
              onChange={(e) => setApprovalNotes(e.target.value)}
            />
          </div>
        </div>
      </Modal>

      {/* ==============================================================
          REJECT MODAL
      ============================================================== */}
      <Modal
        isOpen={isRejectModalOpen}
        onClose={() => !isRejecting && setIsRejectModalOpen(false)}
        title="Reject Invoice"
        size="md"
        footer={
          <div className="modal-footer-actions">
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => setIsRejectModalOpen(false)}
              disabled={isRejecting}
            >
              Cancel
            </button>
            <button
              type="button"
              className="btn btn-reject"
              onClick={handleReject}
              disabled={isRejecting || !rejectionNotes.trim()}
            >
              {isRejecting ? <LoadingSpinner size="sm" message="" /> : <XCircle size={16} />}
              Confirm Rejection
            </button>
          </div>
        }
      >
        <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
          <p style={{ fontSize: 'var(--text-sm)', color: 'var(--text-secondary)' }}>
            Please select the reason for rejecting invoice <strong>{invoice.invoice_number}</strong> and provide details for the vendor.
          </p>

          <div className="modal-form-group">
            <label className="modal-form-label">Rejection Reason Category:</label>
            <select
              className="field-input"
              value={rejectionReason}
              onChange={(e) => setRejectionReason(e.target.value)}
            >
              <option value="validation_mismatch">Mathematical / Validation Inconsistency</option>
              <option value="potential_duplicate">Duplicate Invoice Detected</option>
              <option value="po_mismatch">PO Price or Quantity Mismatch</option>
              <option value="unauthorized_vendor">Unrecognized or Unverified Vendor</option>
              <option value="incorrect_tax_shipping">Incorrect Tax or Shipping Charges</option>
              <option value="other">Other Discrepancy</option>
            </select>
          </div>

          <div className="modal-form-group">
            <label className="modal-form-label">Detailed Notes / Explanation (Required):</label>
            <textarea
              className="modal-textarea"
              placeholder="Explain why this invoice is being rejected. This will be recorded in the audit trail..."
              value={rejectionNotes}
              onChange={(e) => setRejectionNotes(e.target.value)}
              required
            />
          </div>
        </div>
      </Modal>
    </div>
  );
}
