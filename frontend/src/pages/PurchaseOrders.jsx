import React, { useState, useEffect, useCallback } from 'react';
import {
  ShoppingCart,
  Upload,
  Plus,
  RefreshCw,
  Search,
  Eye,
  Calendar,
  DollarSign,
  Building2,
  FileText,
  CheckCircle2,
} from 'lucide-react';
import { purchaseOrdersApi } from '../api/endpoints';
import { useToast } from '../context/ToastContext';
import DataTable from '../components/common/DataTable';
import FileUpload from '../components/common/FileUpload';
import Modal from '../components/common/Modal';
import StatusBadge from '../components/common/StatusBadge';
import LoadingSpinner from '../components/common/LoadingSpinner';
import EmptyState from '../components/common/EmptyState';
import { MetricCard } from '../components/common/Card';
import './PurchaseOrders.css';

function formatDate(dateStr) {
  if (!dateStr) return '—';
  try {
    const d = new Date(dateStr);
    return isNaN(d.getTime())
      ? dateStr
      : d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
  } catch {
    return dateStr;
  }
}

function formatCurrency(val, currency = 'USD') {
  if (val === null || val === undefined || isNaN(val)) return '$0.00';
  try {
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: currency || 'USD',
      minimumFractionDigits: 2,
    }).format(val);
  } catch {
    return `$${Number(val).toFixed(2)}`;
  }
}

export default function PurchaseOrders() {
  const toast = useToast();

  const [loading, setLoading] = useState(true);
  const [purchaseOrders, setPurchaseOrders] = useState([]);
  const [selectedPO, setSelectedPO] = useState(null);
  const [isDetailModalOpen, setIsDetailModalOpen] = useState(false);
  const [isUploadModalOpen, setIsUploadModalOpen] = useState(false);
  const [uploadFile, setUploadFile] = useState(null);
  const [isUploading, setIsUploading] = useState(false);

  const fetchPOs = useCallback(async () => {
    setLoading(true);
    try {
      const res = await purchaseOrdersApi.list();
      setPurchaseOrders(res?.items || res || []);
    } catch (err) {
      toast.error('Failed to load purchase orders.', 'Error');
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    fetchPOs();
  }, [fetchPOs]);

  const handleUploadSubmit = async () => {
    if (!uploadFile) {
      toast.error('Please choose a purchase order document to upload.');
      return;
    }

    const formData = new FormData();
    formData.append('file', uploadFile);

    setIsUploading(true);
    try {
      await purchaseOrdersApi.upload(formData);
      toast.success('Purchase order uploaded and extracted successfully!', 'Uploaded');
      setIsUploadModalOpen(false);
      setUploadFile(null);
      fetchPOs();
    } catch (err) {
      toast.error(err.data?.detail || err.message || 'Failed to process purchase order.', 'Upload Error');
    } finally {
      setIsUploading(false);
    }
  };

  const handleRowClick = async (po) => {
    try {
      const fullPO = await purchaseOrdersApi.get(po.id);
      setSelectedPO(fullPO);
      setIsDetailModalOpen(true);
    } catch {
      setSelectedPO(po);
      setIsDetailModalOpen(true);
    }
  };

  const totalAmount = purchaseOrders.reduce((sum, po) => sum + (Number(po.total_amount) || 0), 0);

  const columns = [
    {
      key: 'po_number',
      label: 'PO Number',
      sortable: true,
      render: (val) => <span className="po-number-link">{val || 'DRAFT-PO'}</span>,
    },
    {
      key: 'vendor_name',
      label: 'Vendor Name',
      sortable: true,
      render: (val) => val || '—',
    },
    {
      key: 'po_date',
      label: 'Issue Date',
      sortable: true,
      render: (val) => formatDate(val),
    },
    {
      key: 'total_amount',
      label: 'Total Amount',
      sortable: true,
      render: (val, row) => (
        <span className="po-amount-text">{formatCurrency(val, row.currency)}</span>
      ),
    },
    {
      key: 'status',
      label: 'Status',
      sortable: true,
      render: (val) => <StatusBadge status={val} />,
    },
    {
      key: 'actions',
      label: 'Actions',
      render: (_, row) => (
        <button
          type="button"
          className="table-action-btn"
          onClick={(e) => {
            e.stopPropagation();
            handleRowClick(row);
          }}
          title="View PO Details"
        >
          <Eye size={16} />
          <span>View</span>
        </button>
      ),
    },
  ];

  return (
    <div className="po-container">
      {/* Page Header */}
      <div className="po-header-bar">
        <div>
          <h1 className="po-title">Purchase Orders (PO)</h1>
          <p className="po-subtitle">
            Upload and maintain baseline commitments for automated 2-way invoice matching
          </p>
        </div>
        <div className="po-header-actions">
          <button
            type="button"
            className="refresh-btn"
            onClick={fetchPOs}
            disabled={loading}
          >
            <RefreshCw size={16} className={loading ? 'spinning' : ''} />
            <span>Refresh</span>
          </button>
          <button
            type="button"
            className="primary-action-btn"
            onClick={() => setIsUploadModalOpen(true)}
          >
            <Upload size={16} />
            <span>Upload PO Document</span>
          </button>
        </div>
      </div>

      {/* Metric Cards */}
      <div className="po-metrics-grid">
        <MetricCard
          title="Total Purchase Orders"
          value={purchaseOrders.length}
          subtitle="Active procurement records"
          icon={<ShoppingCart size={20} />}
          status="primary"
        />
        <MetricCard
          title="Committed Budget"
          value={formatCurrency(totalAmount)}
          subtitle="Total PO face value"
          icon={<DollarSign size={20} />}
          status="success"
        />
        <MetricCard
          title="Fully Matched"
          value={purchaseOrders.filter((p) => p.status === 'matched').length}
          subtitle="Reconciled with supplier invoices"
          icon={<CheckCircle2 size={20} />}
          status="info"
        />
      </div>

      {/* Main Table */}
      <div className="po-table-card">
        <DataTable
          columns={columns}
          data={purchaseOrders}
          loading={loading}
          searchable={true}
          searchPlaceholder="Search by PO number or vendor..."
          emptyMessage="No purchase orders found. Upload a PO PDF/image to initialize 2-way matching baseline."
          emptyIcon={ShoppingCart}
          onRowClick={handleRowClick}
          pagination={true}
        />
      </div>

      {/* Upload Modal */}
      <Modal
        isOpen={isUploadModalOpen}
        onClose={() => {
          if (!isUploading) {
            setIsUploadModalOpen(false);
            setUploadFile(null);
          }
        }}
        title="Upload Purchase Order Document"
        size="md"
        footer={
          <div className="modal-footer-actions">
            <button
              type="button"
              className="modal-cancel-btn"
              onClick={() => setIsUploadModalOpen(false)}
              disabled={isUploading}
            >
              Cancel
            </button>
            <button
              type="button"
              className="modal-confirm-btn"
              onClick={handleUploadSubmit}
              disabled={!uploadFile || isUploading}
            >
              {isUploading ? (
                <span className="btn-loading-content">
                  <LoadingSpinner size="sm" color="white" />
                  <span>Extracting PO...</span>
                </span>
              ) : (
                <span>Upload & Extract</span>
              )}
            </button>
          </div>
        }
      >
        <div className="upload-modal-content">
          <p className="upload-instructions">
            Upload digital PDFs, scanned purchase orders, or high-resolution images. Our pipeline will extract
            line items, quantities, agreed unit rates, and vendor details.
          </p>
          <FileUpload
            onFileSelect={(file) => setUploadFile(file)}
            accept=".pdf,.png,.jpg,.jpeg,.tiff,.tif"
            maxSizeMB={50}
            label="Drop purchase order file here, or browse"
            description="Supports PDF, PNG, JPG, TIFF up to 50MB"
          />
        </div>
      </Modal>

      {/* Detail Modal */}
      <Modal
        isOpen={isDetailModalOpen}
        onClose={() => setIsDetailModalOpen(false)}
        title={`Purchase Order: ${selectedPO?.po_number || 'Details'}`}
        size="lg"
      >
        {selectedPO && (
          <div className="po-detail-content">
            <div className="detail-meta-grid">
              <div className="meta-item">
                <span className="meta-label">Vendor Name</span>
                <span className="meta-val bold">{selectedPO.vendor_name || '—'}</span>
              </div>
              <div className="meta-item">
                <span className="meta-label">PO Date</span>
                <span className="meta-val">{formatDate(selectedPO.po_date)}</span>
              </div>
              <div className="meta-item">
                <span className="meta-label">Total Amount</span>
                <span className="meta-val bold price">{formatCurrency(selectedPO.total_amount, selectedPO.currency)}</span>
              </div>
              <div className="meta-item">
                <span className="meta-label">Status</span>
                <span className="meta-val"><StatusBadge status={selectedPO.status} /></span>
              </div>
            </div>

            <div className="detail-section-title">Line Items</div>
            {selectedPO.line_items && selectedPO.line_items.length > 0 ? (
              <div className="line-items-table-wrapper">
                <table className="po-line-items-table">
                  <thead>
                    <tr>
                      <th>#</th>
                      <th>Description</th>
                      <th>Qty</th>
                      <th>Unit Price</th>
                      <th>Line Total</th>
                    </tr>
                  </thead>
                  <tbody>
                    {selectedPO.line_items.map((item, idx) => (
                      <tr key={item.id || idx}>
                        <td>{item.line_number || idx + 1}</td>
                        <td className="item-desc">{item.description || '—'}</td>
                        <td>{item.quantity ?? '—'}</td>
                        <td>{formatCurrency(item.unit_price, selectedPO.currency)}</td>
                        <td className="bold">{formatCurrency(item.line_total, selectedPO.currency)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="no-items-text">No detailed line items parsed from this document.</p>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
}
