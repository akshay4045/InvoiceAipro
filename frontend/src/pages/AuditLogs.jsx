import React, { useState, useEffect, useCallback } from 'react';
import {
  ScrollText,
  Search,
  RefreshCw,
  Clock,
  Shield,
  Activity,
  User,
  Globe,
  Tag,
  ChevronDown,
  ChevronRight,
} from 'lucide-react';
import { auditApi } from '../api/endpoints';
import { useToast } from '../context/ToastContext';
import DataTable from '../components/common/DataTable';
import LoadingSpinner from '../components/common/LoadingSpinner';
import EmptyState from '../components/common/EmptyState';
import './AuditLogs.css';

function formatDate(dateStr) {
  if (!dateStr) return '—';
  try {
    const d = new Date(dateStr);
    return isNaN(d.getTime())
      ? dateStr
      : d.toLocaleString('en-US', {
          year: 'numeric',
          month: 'short',
          day: 'numeric',
          hour: '2-digit',
          minute: '2-digit',
          second: '2-digit',
        });
  } catch {
    return dateStr;
  }
}

export default function AuditLogs() {
  const toast = useToast();

  const [logs, setLogs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [actionFilter, setActionFilter] = useState('');
  const [expandedRowId, setExpandedRowId] = useState(null);

  const fetchLogs = useCallback(async () => {
    setLoading(true);
    try {
      const res = await auditApi.getLogs({
        page_size: 100,
        action: actionFilter || undefined,
      });
      setLogs(res?.items || res || []);
    } catch (err) {
      toast.error('Failed to load compliance audit logs.', 'Audit Error');
    } finally {
      setLoading(false);
    }
  }, [actionFilter, toast]);

  useEffect(() => {
    fetchLogs();
  }, [fetchLogs]);

  const toggleExpand = (id) => {
    setExpandedRowId((prev) => (prev === id ? null : id));
  };

  const columns = [
    {
      key: 'created_at',
      label: 'Timestamp (UTC)',
      sortable: true,
      render: (val) => (
        <span className="log-timestamp">
          <Clock size={14} className="time-icon" />
          <span>{formatDate(val)}</span>
        </span>
      ),
    },
    {
      key: 'action',
      label: 'Action Event',
      sortable: true,
      render: (val) => <span className="action-tag">{val}</span>,
    },
    {
      key: 'entity_type',
      label: 'Entity',
      sortable: true,
      render: (val, row) => (
        <span className="entity-tag">
          {val}: <span className="entity-id-code">{String(row.entity_id || '').slice(0, 8)}...</span>
        </span>
      ),
    },
    {
      key: 'ip_address',
      label: 'Origin IP',
      render: (val) => (
        <span className="ip-cell">
          <Globe size={13} className="globe-icon" />
          <span>{val || '127.0.0.1'}</span>
        </span>
      ),
    },
    {
      key: 'details',
      label: 'Audit Payload',
      render: (val, row) => {
        const isExpanded = expandedRowId === row.id;
        const detailsStr = typeof val === 'object' ? JSON.stringify(val) : String(val || '{}');
        return (
          <button
            type="button"
            className="details-toggle-btn"
            onClick={(e) => {
              e.stopPropagation();
              toggleExpand(row.id);
            }}
          >
            {isExpanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
            <span>{isExpanded ? 'Hide Raw JSON' : 'Inspect Details'}</span>
          </button>
        );
      },
    },
  ];

  return (
    <div className="audit-container">
      {/* Header */}
      <div className="audit-header-bar">
        <div>
          <h1 className="audit-title">Security & Compliance Audit Trail</h1>
          <p className="audit-subtitle">
            Immutable tenant event ledger tracking every document extraction, approval, and user authentication
          </p>
        </div>
        <button
          type="button"
          className="refresh-btn"
          onClick={fetchLogs}
          disabled={loading}
        >
          <RefreshCw size={16} className={loading ? 'spinning' : ''} />
          <span>Refresh Logs</span>
        </button>
      </div>

      {/* Filter Card */}
      <div className="audit-filter-card">
        <label htmlFor="action-filter" className="filter-label">
          Filter by Event Action:
        </label>
        <select
          id="action-filter"
          value={actionFilter}
          onChange={(e) => setActionFilter(e.target.value)}
          className="audit-select"
        >
          <option value="">All Security Events</option>
          <option value="USER_LOGIN">USER_LOGIN</option>
          <option value="USER_AND_COMPANY_REGISTERED">USER_AND_COMPANY_REGISTERED</option>
          <option value="INVOICE_PROCESSED">INVOICE_PROCESSED</option>
          <option value="INVOICE_APPROVED">INVOICE_APPROVED</option>
          <option value="INVOICE_REJECTED">INVOICE_REJECTED</option>
          <option value="INVOICE_UPDATED">INVOICE_UPDATED</option>
          <option value="PO_UPLOADED">PO_UPLOADED</option>
        </select>
      </div>

      {/* Audit Log Table */}
      <div className="audit-table-card">
        <DataTable
          columns={columns}
          data={logs}
          loading={loading}
          searchable={true}
          searchPlaceholder="Search audit events by action, IP, or entity ID..."
          emptyMessage="No audit log entries recorded matching criteria."
          emptyIcon={ScrollText}
          pagination={true}
        />
      </div>

      {/* Expanded Details Drawer/Modal */}
      {expandedRowId && (
        <div className="audit-details-banner">
          <div className="details-header">
            <span className="details-heading">Event Details Payload: ID {expandedRowId}</span>
            <button
              type="button"
              className="close-details-btn"
              onClick={() => setExpandedRowId(null)}
            >
              Close
            </button>
          </div>
          <pre className="json-display">
            {JSON.stringify(
              logs.find((l) => l.id === expandedRowId)?.details || {},
              null,
              2
            )}
          </pre>
        </div>
      )}
    </div>
  );
}
