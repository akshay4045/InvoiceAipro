import React, { useState, useEffect, useCallback } from 'react';
import {
  FileBarChart,
  Download,
  Filter,
  RefreshCw,
  Search,
  Calendar,
  FileSpreadsheet,
  Building2,
  FileText,
  Clock,
} from 'lucide-react';
import { reportsApi } from '../api/endpoints';
import { useToast } from '../context/ToastContext';
import DataTable from '../components/common/DataTable';
import StatusBadge from '../components/common/StatusBadge';
import LoadingSpinner from '../components/common/LoadingSpinner';
import EmptyState from '../components/common/EmptyState';
import './Reports.css';

function formatCurrency(val) {
  if (val === null || val === undefined || isNaN(val)) return '$0.00';
  return `$${Number(val).toFixed(2)}`;
}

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

export default function Reports() {
  const toast = useToast();

  const [reportType, setReportType] = useState('invoices'); // 'invoices' | 'vendors'
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(false);
  const [reportData, setReportData] = useState([]);
  const [statusFilter, setStatusFilter] = useState('');
  const [searchQuery, setSearchQuery] = useState('');

  const loadReport = useCallback(async () => {
    setLoading(true);
    try {
      if (reportType === 'invoices') {
        const res = await reportsApi.getInvoiceReport({
          status: statusFilter || undefined,
          search: searchQuery || undefined,
        });
        setReportData(res?.items || res || []);
      } else {
        const res = await reportsApi.getVendorReport();
        setReportData(res?.items || res || []);
      }
    } catch (err) {
      toast.error('Failed to generate report dataset.', 'Report Error');
    } finally {
      setLoading(false);
    }
  }, [reportType, statusFilter, searchQuery, toast]);

  useEffect(() => {
    loadReport();
  }, [loadReport]);

  const handleExportCsv = async () => {
    setExporting(true);
    try {
      await reportsApi.exportCsv(reportType, {
        status: statusFilter || undefined,
        search: searchQuery || undefined,
      });
      toast.success(`${reportType.toUpperCase()} report exported successfully!`, 'CSV Export Complete');
    } catch (err) {
      toast.error('Failed to export CSV file.', 'Export Error');
    } finally {
      setExporting(false);
    }
  };

  const invoiceColumns = [
    {
      key: 'invoice_number',
      label: 'Invoice #',
      sortable: true,
      render: (val) => <span className="bold-text">{val || 'PENDING'}</span>,
    },
    {
      key: 'vendor_name',
      label: 'Vendor',
      sortable: true,
      render: (val) => val || '—',
    },
    {
      key: 'invoice_date',
      label: 'Invoice Date',
      sortable: true,
      render: (val) => formatDate(val),
    },
    {
      key: 'total_amount',
      label: 'Amount',
      sortable: true,
      render: (val, row) => <span className="currency-text">{formatCurrency(val)}</span>,
    },
    {
      key: 'status',
      label: 'Approval Status',
      sortable: true,
      render: (val) => <StatusBadge status={val} />,
    },
    {
      key: 'risk_level',
      label: 'Risk Tier',
      sortable: true,
      render: (val) => <StatusBadge status={val || 'low'} />,
    },
  ];

  const vendorColumns = [
    {
      key: 'vendor_name',
      label: 'Vendor Name',
      sortable: true,
      render: (val) => <span className="bold-text">{val}</span>,
    },
    {
      key: 'invoice_count',
      label: 'Invoices',
      sortable: true,
      render: (val) => val ?? 0,
    },
    {
      key: 'total_amount',
      label: 'Cumulative Spend',
      sortable: true,
      render: (val) => <span className="currency-text">{formatCurrency(val)}</span>,
    },
    {
      key: 'avg_risk',
      label: 'Average Risk',
      sortable: true,
      render: (val) => (
        <span className={`risk-tag ${Number(val) > 50 ? 'high' : 'low'}`}>
          {Math.round(val ?? 0)}/100
        </span>
      ),
    },
  ];

  return (
    <div className="reports-container">
      {/* Header */}
      <div className="reports-header-bar">
        <div>
          <h1 className="reports-title">Financial Audit & Export Reports</h1>
          <p className="reports-subtitle">
            Export structured reconciliation ledgers and vendor risk summaries
          </p>
        </div>
        <div className="reports-actions">
          <button
            type="button"
            className="refresh-btn"
            onClick={loadReport}
            disabled={loading}
          >
            <RefreshCw size={16} className={loading ? 'spinning' : ''} />
            <span>Generate</span>
          </button>
          <button
            type="button"
            className="primary-action-btn"
            onClick={handleExportCsv}
            disabled={exporting || loading}
          >
            {exporting ? (
              <span className="btn-loading-content">
                <LoadingSpinner size="sm" color="white" />
                <span>Downloading...</span>
              </span>
            ) : (
              <>
                <Download size={16} />
                <span>Export CSV File</span>
              </>
            )}
          </button>
        </div>
      </div>

      {/* Filter / Selector Bar */}
      <div className="report-filter-card">
        <div className="filter-tabs">
          <button
            type="button"
            className={`tab-btn ${reportType === 'invoices' ? 'active' : ''}`}
            onClick={() => setReportType('invoices')}
          >
            <FileText size={16} />
            <span>Invoice Processing Report</span>
          </button>
          <button
            type="button"
            className={`tab-btn ${reportType === 'vendors' ? 'active' : ''}`}
            onClick={() => setReportType('vendors')}
          >
            <Building2 size={16} />
            <span>Vendor Exposure Report</span>
          </button>
        </div>

        {reportType === 'invoices' && (
          <div className="filter-controls">
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="filter-select"
            >
              <option value="">All Processing Statuses</option>
              <option value="uploaded">Uploaded</option>
              <option value="extracted">Extracted</option>
              <option value="validated">Validated</option>
              <option value="matched">Matched</option>
              <option value="approved">Approved</option>
              <option value="rejected">Rejected</option>
            </select>
          </div>
        )}
      </div>

      {/* Report Table Card */}
      <div className="report-table-card">
        <DataTable
          columns={reportType === 'invoices' ? invoiceColumns : vendorColumns}
          data={reportData}
          loading={loading}
          searchable={true}
          searchPlaceholder="Search within generated ledger..."
          emptyMessage="No matching data found for the current filter parameters."
          emptyIcon={FileBarChart}
          pagination={true}
        />
      </div>
    </div>
  );
}
