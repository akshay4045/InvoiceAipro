import React, { useState, useEffect, useCallback } from 'react';
import {
  Building2,
  Plus,
  RefreshCw,
  Search,
  Eye,
  Mail,
  Phone,
  MapPin,
  ShieldAlert,
  DollarSign,
  FileText,
  User,
} from 'lucide-react';
import { vendorsApi } from '../api/endpoints';
import { useToast } from '../context/ToastContext';
import DataTable from '../components/common/DataTable';
import Modal from '../components/common/Modal';
import StatusBadge from '../components/common/StatusBadge';
import LoadingSpinner from '../components/common/LoadingSpinner';
import EmptyState from '../components/common/EmptyState';
import { MetricCard } from '../components/common/Card';
import './Vendors.css';

function formatCurrency(val) {
  if (val === null || val === undefined || isNaN(val)) {
    return '₹0.00';
  }

  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(val);
}

export default function Vendors() {
  const toast = useToast();

  const [vendors, setVendors] = useState([]);
  const [loading, setLoading] = useState(true);
  const [isAddModalOpen, setIsAddModalOpen] = useState(false);
  const [selectedVendor, setSelectedVendor] = useState(null);
  const [isDetailModalOpen, setIsDetailModalOpen] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const [formData, setFormData] = useState({
    name: '',
    tax_id: '',
    email: '',
    phone: '',
    address: '',
    contact_person: '',
    payment_terms: 'Net 30',
  });

  const fetchVendors = useCallback(async () => {
    setLoading(true);
    try {
      const res = await vendorsApi.list();
      setVendors(res?.items || res || []);
    } catch (err) {
      toast.error('Failed to load vendors database.', 'Error');
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    fetchVendors();
  }, [fetchVendors]);

  const handleInputChange = (e) => {
    const { name, value } = e.target;
    setFormData((prev) => ({ ...prev, [name]: value }));
  };

  const handleAddSubmit = async (e) => {
    e.preventDefault();
    if (!formData.name.trim()) {
      toast.error('Vendor name is required.');
      return;
    }

    setIsSubmitting(true);
    try {
      await vendorsApi.create({
        name: formData.name.trim(),
        tax_id: formData.tax_id.trim() || undefined,
        email: formData.email.trim() || undefined,
        phone: formData.phone.trim() || undefined,
        address: formData.address.trim() || undefined,
        contact_person: formData.contact_person.trim() || undefined,
        payment_terms: formData.payment_terms || undefined,
      });

      toast.success('Supplier profile created successfully!', 'Vendor Created');
      setIsAddModalOpen(false);
      setFormData({
        name: '',
        tax_id: '',
        email: '',
        phone: '',
        address: '',
        contact_person: '',
        payment_terms: 'Net 30',
      });
      fetchVendors();
    } catch (err) {
      toast.error(err.data?.detail || err.message || 'Failed to create vendor record.', 'Error');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleRowClick = async (vendor) => {
    try {
      const full = await vendorsApi.get(vendor.id);
      setSelectedVendor(full);
      setIsDetailModalOpen(true);
    } catch {
      setSelectedVendor(vendor);
      setIsDetailModalOpen(true);
    }
  };

  const totalSpend = vendors.reduce((sum, v) => sum + (Number(v.total_amount) || 0), 0);
  const highRiskCount = vendors.filter((v) => (v.risk_level || '').toLowerCase() === 'high').length;

  const columns = [
    {
      key: 'name',
      label: 'Vendor Name',
      sortable: true,
      render: (val) => <span className="vendor-name-bold">{val}</span>,
    },
    {
      key: 'total_invoices',
      label: 'Invoices',
      sortable: true,
      render: (val) => val ?? 0,
    },
    {
      key: 'total_amount',
      label: 'Total Spend',
      sortable: true,
      render: (val) => <span className="currency-val">{formatCurrency(val)}</span>,
    },
    {
      key: 'risk_score',
      label: 'Risk Score',
      sortable: true,
      render: (val) => (
        <span className={`risk-pill ${Number(val) > 60 ? 'high' : Number(val) > 30 ? 'medium' : 'low'}`}>
          {val ?? 0}/100
        </span>
      ),
    },
    {
      key: 'risk_level',
      label: 'Risk Level',
      sortable: true,
      render: (val) => <StatusBadge status={val || 'low'} />,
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
        >
          <Eye size={16} />
          <span>Details</span>
        </button>
      ),
    },
  ];

  return (
    <div className="vendors-container">
      {/* Header */}
      <div className="vendors-header-bar">
        <div>
          <h1 className="vendors-title">Vendor Directory & Risk Registry</h1>
          <p className="vendors-subtitle">
            Centralized supplier master data, transaction volumes, and automated trust metrics
          </p>
        </div>
        <div className="vendors-actions">
          <button
            type="button"
            className="refresh-btn"
            onClick={fetchVendors}
            disabled={loading}
          >
            <RefreshCw size={16} className={loading ? 'spinning' : ''} />
            <span>Refresh</span>
          </button>
          <button
            type="button"
            className="primary-action-btn"
            onClick={() => setIsAddModalOpen(true)}
          >
            <Plus size={16} />
            <span>Add Supplier</span>
          </button>
        </div>
      </div>

      {/* Metrics */}
      <div className="vendors-metrics-grid">
        <MetricCard
          title="Active Suppliers"
          value={vendors.length}
          subtitle="Registered vendor accounts"
          icon={<Building2 size={20} />}
          status="primary"
        />
        <MetricCard
          title="Total Lifetime Spend"
          value={formatCurrency(totalSpend)}
          subtitle="Processed across all POs & invoices"
          icon={<DollarSign size={20} />}
          status="success"
        />
        <MetricCard
          title="High Risk Suppliers"
          value={highRiskCount}
          subtitle="Score > 60 or repetitive anomalies"
          icon={<ShieldAlert size={20} />}
          status={highRiskCount > 0 ? 'error' : 'default'}
        />
      </div>

      {/* Table */}
      <div className="vendors-table-card">
        <DataTable
          columns={columns}
          data={vendors}
          loading={loading}
          searchable={true}
          searchPlaceholder="Search vendor by name or tax ID..."
          emptyMessage="No vendors found. Suppliers are automatically registered when processing invoices or can be added manually."
          emptyIcon={Building2}
          onRowClick={handleRowClick}
          pagination={true}
        />
      </div>

      {/* Add Vendor Modal */}
      <Modal
        isOpen={isAddModalOpen}
        onClose={() => !isSubmitting && setIsAddModalOpen(false)}
        title="Add Approved Supplier"
        size="md"
        footer={
          <div className="modal-footer-actions">
            <button
              type="button"
              className="modal-cancel-btn"
              onClick={() => setIsAddModalOpen(false)}
              disabled={isSubmitting}
            >
              Cancel
            </button>
            <button
              type="button"
              className="modal-confirm-btn"
              onClick={handleAddSubmit}
              disabled={isSubmitting}
            >
              {isSubmitting ? (
                <span className="btn-loading-content">
                  <LoadingSpinner size="sm" color="white" />
                  <span>Registering...</span>
                </span>
              ) : (
                <span>Save Supplier</span>
              )}
            </button>
          </div>
        }
      >
        <form onSubmit={handleAddSubmit} className="add-vendor-form">
          <div className="form-group">
            <label className="form-label">Vendor / Company Legal Name *</label>
            <input
              type="text"
              name="name"
              required
              placeholder="e.g. Dell Technologies LLC"
              value={formData.name}
              onChange={handleInputChange}
              className="form-input"
            />
          </div>

          <div className="form-row">
            <div className="form-group flex-1">
              <label className="form-label">Tax ID / GSTIN / VAT</label>
              <input
                type="text"
                name="tax_id"
                placeholder="e.g. US123456789"
                value={formData.tax_id}
                onChange={handleInputChange}
                className="form-input"
              />
            </div>
            <div className="form-group flex-1">
              <label className="form-label">Payment Terms</label>
              <select
                name="payment_terms"
                value={formData.payment_terms}
                onChange={handleInputChange}
                className="form-input"
              >
                <option value="Net 15">Net 15</option>
                <option value="Net 30">Net 30</option>
                <option value="Net 45">Net 45</option>
                <option value="Net 60">Net 60</option>
                <option value="Due on Receipt">Due on Receipt</option>
              </select>
            </div>
          </div>

          <div className="form-row">
            <div className="form-group flex-1">
              <label className="form-label">Contact Email</label>
              <input
                type="email"
                name="email"
                placeholder="accounts@vendor.com"
                value={formData.email}
                onChange={handleInputChange}
                className="form-input"
              />
            </div>
            <div className="form-group flex-1">
              <label className="form-label">Phone Number</label>
              <input
                type="text"
                name="phone"
                placeholder="+1 (555) 000-0000"
                value={formData.phone}
                onChange={handleInputChange}
                className="form-input"
              />
            </div>
          </div>

          <div className="form-group">
            <label className="form-label">Office Address</label>
            <input
              type="text"
              name="address"
              placeholder="100 Enterprise Way, Suite 400"
              value={formData.address}
              onChange={handleInputChange}
              className="form-input"
            />
          </div>
        </form>
      </Modal>

      {/* Vendor Detail Modal */}
      <Modal
        isOpen={isDetailModalOpen}
        onClose={() => setIsDetailModalOpen(false)}
        title={selectedVendor?.name || 'Vendor Profile'}
        size="lg"
      >
        {selectedVendor && (
          <div className="vendor-detail-body">
            <div className="vendor-meta-box">
              <div className="meta-col">
                <span className="meta-title">Tax ID</span>
                <span className="meta-info">{selectedVendor.tax_id || 'Not registered'}</span>
              </div>
              <div className="meta-col">
                <span className="meta-title">Payment Terms</span>
                <span className="meta-info">{selectedVendor.payment_terms || 'Standard'}</span>
              </div>
              <div className="meta-col">
                <span className="meta-title">Risk Assessment</span>
                <span className="meta-info">
                  <StatusBadge status={selectedVendor.risk_level || 'low'} />
                </span>
              </div>
              <div className="meta-col">
                <span className="meta-title">Risk Score</span>
                <span className="meta-info bold">{selectedVendor.risk_score ?? 0}/100</span>
              </div>
            </div>

            <div className="vendor-contact-info">
              <div className="contact-row">
                <Mail size={16} className="contact-icon" />
                <span>{selectedVendor.email || 'No email on file'}</span>
              </div>
              <div className="contact-row">
                <Phone size={16} className="contact-icon" />
                <span>{selectedVendor.phone || 'No phone on file'}</span>
              </div>
              <div className="contact-row">
                <MapPin size={16} className="contact-icon" />
                <span>{selectedVendor.address || 'No physical address specified'}</span>
              </div>
            </div>

            <div className="vendor-stats-summary">
              <div className="stat-card">
                <span className="stat-num">{selectedVendor.total_invoices ?? 0}</span>
                <span className="stat-lbl">Processed Invoices</span>
              </div>
              <div className="stat-card">
                <span className="stat-num">{formatCurrency(selectedVendor.total_amount)}</span>
                <span className="stat-lbl">Aggregate Cumulative Spend</span>
              </div>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
