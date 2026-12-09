import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Upload,
  Plus,
  FileText,
  RefreshCw,
  Search,
  Eye,
  AlertCircle,
  CheckCircle2,
  IndianRupee,
  Clock,
  ShieldAlert,
  X,
  FileCheck,
} from 'lucide-react';
import { invoicesApi } from '../api/endpoints';
import { useToast } from '../context/ToastContext';
import DataTable from '../components/common/DataTable';
import FileUpload from '../components/common/FileUpload';
import Modal from '../components/common/Modal';
import StatusBadge from '../components/common/StatusBadge';
import LoadingSpinner from '../components/common/LoadingSpinner';
import EmptyState from '../components/common/EmptyState';
import { MetricCard } from '../components/common/Card';
import './Invoices.css';

/**
 * Format date string into human-readable representation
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
 * Format numeric value to currency
 */
function formatCurrency(amount, currency = 'INR') {
  if (amount === null || amount === undefined || isNaN(amount)) {
    return '₹0.00';
  }

  try {
    return new Intl.NumberFormat('en-IN', {
      style: 'currency',
      currency: currency || 'INR',
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(amount);
  } catch {
    return `₹${Number(amount).toFixed(2)}`;
  }
}


export default function Invoices() {
  const navigate = useNavigate();
  const toast = useToast();

  // Invoices list state
  const [invoices, setInvoices] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [error, setError] = useState(null);

  // Filters state
  const [statusFilter, setStatusFilter] = useState('');
  const [riskFilter, setRiskFilter] = useState('');
  const [searchTerm, setSearchTerm] = useState('');

  // Upload modal state
  const [isUploadModalOpen, setIsUploadModalOpen] = useState(false);
  const [selectedFile, setSelectedFile] = useState(null);
  const [isUploading, setIsUploading] = useState(false);
  const [uploadError, setUploadError] = useState(null);

  // Metrics summary derived from invoices
  const metrics = useMemo(() => {
    const totalCount = invoices.length;
    const totalAmount = invoices.reduce((sum, inv) => sum + (Number(inv.total_amount) || 0), 0);
    const pendingReview = invoices.filter((inv) =>
      ['extracted', 'validated', 'partially_matched', 'uploaded'].includes(inv.status)
    ).length;
    const highRiskCount = invoices.filter(
      (inv) => inv.risk_level === 'high' || inv.risk_level === 'critical'
    ).length;

    return {
      totalCount,
      totalAmount,
      pendingReview,
      highRiskCount,
    };
  }, [invoices]);

  /**
   * Fetch invoices from API
   */
  const fetchInvoices = useCallback(
    async (showLoadingState = true) => {
      if (showLoadingState) {
        setIsLoading(true);
      } else {
        setIsRefreshing(true);
      }
      setError(null);

      try {
        const params = {};
        if (statusFilter) params.status = statusFilter;
        if (riskFilter) params.risk_level = riskFilter;
        if (searchTerm.trim()) params.search = searchTerm.trim();

        const response = await invoicesApi.list(params);

        // Normalize response data structure
        let items = [];
        if (Array.isArray(response)) {
          items = response;
        } else if (response && Array.isArray(response.items)) {
          items = response.items;
        } else if (response && Array.isArray(response.data)) {
          items = response.data;
        }

        setInvoices(items);
      } catch (err) {
        console.error('Failed to load invoices:', err);
        const errMsg = err.message || 'Failed to fetch invoices. Please try again.';
        setError(errMsg);
        toast.error(errMsg, 'Error loading invoices');
      } finally {
        setIsLoading(false);
        setIsRefreshing(false);
      }
    },
    [statusFilter, riskFilter, searchTerm, toast]
  );

  // Initial fetch and on filter changes
  useEffect(() => {
    fetchInvoices(true);
  }, [fetchInvoices]);

  /**
   * Handle file upload submission
   */
  const handleUploadSubmit = async () => {
    if (!selectedFile) {
      setUploadError('Please select an invoice file to upload.');
      return;
    }

    setIsUploading(true);
    setUploadError(null);

    try {
      const formData = new FormData();
      formData.append('file', selectedFile);

      const result = await invoicesApi.upload(formData);

      toast.success(
        result?.message || 'Invoice uploaded and queued for AI extraction!',
        'Upload Successful'
      );

      // Close modal and reset state
      setIsUploadModalOpen(false);
      setSelectedFile(null);

      // Refresh list to show newly uploaded invoice
      fetchInvoices(false);

      // If the API returned the created invoice ID, optionally direct user or let them stay
      if (result?.id) {
        // Just refresh list
      }
    } catch (err) {
      console.error('Upload failed:', err);
      const errMsg = err.message || 'File upload failed. Please verify format and try again.';
      setUploadError(errMsg);
      toast.error(errMsg, 'Upload Failed');
    } finally {
      setIsUploading(false);
    }
  };

  /**
   * Clear all active filters
   */
  const handleClearFilters = () => {
    setStatusFilter('');
    setRiskFilter('');
    setSearchTerm('');
  };

  const hasActiveFilters = Boolean(statusFilter || riskFilter || searchTerm);

  // DataTable column configuration
  const columns = useMemo(
    () => [
      {
        key: 'invoice_number',
        label: 'Invoice #',
        sortable: true,
        width: '180px',
        render: (value, row) => (
          <div className="invoice-number-cell" title={value || 'No Invoice Number'}>
            <FileText size={16} className="text-muted" />
            <span>{value || 'INV-DRAFT'}</span>
          </div>
        ),
      },
      {
        key: 'vendor_name',
        label: 'Vendor',
        sortable: true,
        render: (value) => (
          <div className="vendor-cell" title={value || 'Unknown Vendor'}>
            {value || 'Unknown Vendor'}
          </div>
        ),
      },
      {
        key: 'invoice_date',
        label: 'Date',
        sortable: true,
        width: '130px',
        render: (value) => formatDate(value),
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
        label: 'Risk Level',
        sortable: true,
        align: 'center',
        width: '130px',
        render: (value) => <StatusBadge risk={value || 'low'} size="sm" />,
      },
      {
        key: 'actions',
        label: 'Actions',
        sortable: false,
        align: 'center',
        width: '100px',
        render: (_, row) => (
          <div className="table-actions-cell" onClick={(e) => e.stopPropagation()}>
            <button
              type="button"
              className="btn-action-icon view-btn"
              title="View Invoice Details"
              onClick={() => navigate(`/invoices/${row.id}`)}
              aria-label={`View invoice ${row.invoice_number || row.id}`}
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
    <div className="invoices-page">
      {/* Page Header */}
      <div className="invoices-header">
        <div className="invoices-header-left">
          <h1 className="invoices-title">
            <FileCheck size={28} style={{ color: 'var(--primary-600)' }} />
            Invoices
          </h1>
          <p className="invoices-subtitle">
            Manage, process, and review AI-extracted invoices and reconciliation signals.
          </p>
        </div>

        <div className="invoices-header-actions">
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => fetchInvoices(false)}
            disabled={isLoading || isRefreshing}
            title="Refresh list"
          >
            <RefreshCw size={16} className={isRefreshing ? 'animate-spin' : ''} />
            Refresh
          </button>

          <button
            type="button"
            className="btn btn-primary"
            onClick={() => {
              setSelectedFile(null);
              setUploadError(null);
              setIsUploadModalOpen(true);
            }}
          >
            <Upload size={16} />
            Upload Invoice
          </button>
        </div>
      </div>

      {/* Overview Metric Cards */}
      <div className="invoices-metrics-grid">
        <MetricCard
          icon={FileText}
          title="Total Invoices"
          value={metrics.totalCount}
          subtitle="Processed to date"
          colorScheme="primary"
        />
        <MetricCard
          icon={IndianRupee}
          title="Total Invoiced Value"
          value={formatCurrency(metrics.totalAmount)}
          subtitle="All currency combined"
          colorScheme="info"
        />
        <MetricCard
          icon={Clock}
          title="Pending Review"
          value={metrics.pendingReview}
          subtitle="Awaiting manual check"
          colorScheme="warning"
          onClick={() => setStatusFilter('extracted')}
        />
        <MetricCard
          icon={ShieldAlert}
          title="High / Critical Risk"
          value={metrics.highRiskCount}
          subtitle="Require urgent audit"
          colorScheme="error"
          onClick={() => setRiskFilter('high')}
        />
      </div>

      {/* Filter and Search Bar */}
      <div className="invoices-filter-bar">
        <div className="invoices-filter-controls">
          {/* Search Field */}
          <div className="search-input-wrap">
            <Search size={16} />
            <input
              type="text"
              placeholder="Search by invoice # or vendor..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
            />
          </div>

          {/* Status Dropdown */}
          <div className="filter-group">
            <label htmlFor="status-select" className="filter-label">
              Status:
            </label>
            <select
              id="status-select"
              className="filter-select"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
            >
              <option value="">All Statuses</option>
              <option value="uploaded">Uploaded</option>
              <option value="extracted">Extracted</option>
              <option value="validated">Validated</option>
              <option value="partially_matched">Partially Matched</option>
              <option value="matched">Matched</option>
              <option value="reviewed">Reviewed</option>
              <option value="approved">Approved</option>
              <option value="rejected">Rejected</option>
            </select>
          </div>

          {/* Risk Level Dropdown */}
          <div className="filter-group">
            <label htmlFor="risk-select" className="filter-label">
              Risk:
            </label>
            <select
              id="risk-select"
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

          {/* Clear Filters Button */}
          {hasActiveFilters && (
            <button
              type="button"
              className="btn-clear-filters"
              onClick={handleClearFilters}
              title="Reset all filters"
            >
              <X size={14} />
              Reset Filters
            </button>
          )}
        </div>
      </div>

      {/* Error Banner */}
      {error && (
        <div className="upload-error-alert" style={{ margin: '0 0 16px 0' }}>
          <AlertCircle size={16} />
          <span>{error}</span>
          <button
            type="button"
            className="btn btn-secondary"
            style={{ marginLeft: 'auto', padding: '4px 10px', fontSize: 'var(--text-xs)' }}
            onClick={() => fetchInvoices(true)}
          >
            Retry
          </button>
        </div>
      )}

      {/* Invoices DataTable */}
      <DataTable
        columns={columns}
        data={invoices}
        loading={isLoading}
        onRowClick={(row) => navigate(`/invoices/${row.id}`)}
        searchable={false} /* Search handled in filter bar */
        pagination={true}
        defaultPageSize={10}
        emptyTitle={hasActiveFilters ? 'No matching invoices' : 'No invoices yet'}
        emptyMessage={
          hasActiveFilters
            ? 'Try adjusting your search criteria or resetting filters to find what you are looking for.'
            : 'Get started by uploading your first vendor invoice for automatic OCR and AI validation.'
        }
        emptyIcon={FileText}
      />

      {/* Upload Invoice Modal */}
      <Modal
        isOpen={isUploadModalOpen}
        onClose={() => {
          if (!isUploading) {
            setIsUploadModalOpen(false);
            setSelectedFile(null);
            setUploadError(null);
          }
        }}
        title="Upload Invoice Document"
        size="md"
        footer={
          <div className="modal-footer-actions">
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => {
                setIsUploadModalOpen(false);
                setSelectedFile(null);
                setUploadError(null);
              }}
              disabled={isUploading}
            >
              Cancel
            </button>

            <button
              type="button"
              className="btn btn-primary"
              onClick={handleUploadSubmit}
              disabled={!selectedFile || isUploading}
            >
              {isUploading ? (
                <>
                  <LoadingSpinner size="sm" message="" />
                  Processing AI Extraction...
                </>
              ) : (
                <>
                  <Upload size={16} />
                  Upload & Process
                </>
              )}
            </button>
          </div>
        }
      >
        <div className="upload-modal-content">
          <FileUpload
            label="Invoice Document"
            description="Drag and drop your invoice file or click to browse"
            accept=".pdf,.png,.jpg,.jpeg,.tiff"
            maxSizeMB={50}
            file={selectedFile}
            onFileSelect={(file) => {
              setSelectedFile(file);
              setUploadError(null);
            }}
            onFileRemove={() => {
              setSelectedFile(null);
              setUploadError(null);
            }}
            disabled={isUploading}
            error={uploadError}
          />

          {isUploading && (
            <div className="upload-progress-container">
              <LoadingSpinner size="md" message="Extracting invoice details..." />
              <div className="upload-progress-text">Running AI OCR & Layout Analysis</div>
              <div className="upload-progress-subtext">
                Detecting vendor, line items, totals, and validation rules. Please wait.
              </div>
            </div>
          )}

          <div className="upload-guidelines">
            <div className="upload-guidelines-title">
              <CheckCircle2 size={14} style={{ color: 'var(--success-600)' }} />
              Supported Documents & Formats:
            </div>
            <ul>
              <li>PDF documents, scanned invoices, receipts, and purchase bills</li>
              <li>Images: PNG, JPG, JPEG, and TIFF</li>
              <li>Maximum file size: 50MB</li>
              <li>Clear scans or digital PDFs yield the highest extraction accuracy</li>
            </ul>
          </div>
        </div>
      </Modal>
    </div>
  );
}
