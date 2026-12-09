import React, { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ShieldAlert,
  AlertTriangle,
  FileWarning,
  CheckCircle2,
  TrendingDown,
  RefreshCw,
  Search,
  Eye,
  ArrowRight,
  ShieldCheck,
} from 'lucide-react';
import {
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  Tooltip,
  Legend,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
} from 'recharts';
import { dashboardApi, invoicesApi } from '../api/endpoints';
import { useToast } from '../context/ToastContext';
import DataTable from '../components/common/DataTable';
import StatusBadge from '../components/common/StatusBadge';
import LoadingSpinner from '../components/common/LoadingSpinner';
import EmptyState from '../components/common/EmptyState';
import { MetricCard } from '../components/common/Card';
import './RiskCenter.css';

function formatCurrency(val, currency = 'USD') {
  if (val === null || val === undefined || isNaN(val)) return '$0.00';
  return `$${Number(val).toFixed(2)}`;
}

export default function RiskCenter() {
  const toast = useToast();
  const navigate = useNavigate();

  const [loading, setLoading] = useState(true);
  const [riskDistribution, setRiskDistribution] = useState(null);
  const [highRiskInvoices, setHighRiskInvoices] = useState([]);

  const fetchRiskData = useCallback(async () => {
    setLoading(true);
    try {
      const [distRes, invRes] = await Promise.allSettled([
        dashboardApi.getRiskDistribution(),
        invoicesApi.list({ limit: 50 }),
      ]);

      if (distRes.status === 'fulfilled') {
        setRiskDistribution(distRes.value);
      }
      if (invRes.status === 'fulfilled') {
        const raw = invRes.value;
        const list = raw?.items || raw || [];
        const filtered = list.filter((inv) => (inv.risk_score || 0) > 30 || inv.risk_level === 'high');
        setHighRiskInvoices(filtered.sort((a, b) => (b.risk_score || 0) - (a.risk_score || 0)));
      }
    } catch (err) {
      toast.error('Failed to load risk center signals.', 'Error');
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    fetchRiskData();
  }, [fetchRiskData]);

  if (loading) {
    return (
      <div className="risk-center-loading">
        <LoadingSpinner size="lg" message="Aggregating fraud signals and heuristic threat vectors..." />
      </div>
    );
  }

  const lowCount = riskDistribution?.low || 0;
  const medCount = riskDistribution?.medium || 0;
  const highCount = riskDistribution?.high || 0;
  const totalAudited = lowCount + medCount + highCount;

  const pieData = [
    { name: 'Low Risk (Score ≤ 30)', value: lowCount, color: '#10B981' },
    { name: 'Medium Risk (31-60)', value: medCount, color: '#F59E0B' },
    { name: 'High Risk (Score > 60)', value: highCount, color: '#EF4444' },
  ].filter((d) => d.value > 0);

  const columns = [
    {
      key: 'invoice_number',
      label: 'Invoice #',
      sortable: true,
      render: (val) => <span className="inv-num-cell">{val || 'PENDING'}</span>,
    },
    {
      key: 'vendor_name',
      label: 'Vendor',
      sortable: true,
      render: (val) => val || '—',
    },
    {
      key: 'total_amount',
      label: 'Total Amount',
      sortable: true,
      render: (val, row) => <span className="amount-cell">{formatCurrency(val, row.currency)}</span>,
    },
    {
      key: 'risk_score',
      label: 'Risk Score',
      sortable: true,
      render: (val) => (
        <span className={`risk-badge-number ${val > 60 ? 'high' : val > 30 ? 'medium' : 'low'}`}>
          {val ?? 0}/100
        </span>
      ),
    },
    {
      key: 'risk_level',
      label: 'Risk Tier',
      sortable: true,
      render: (val) => <StatusBadge status={val || 'low'} />,
    },
    {
      key: 'status',
      label: 'Status',
      sortable: true,
      render: (val) => <StatusBadge status={val} />,
    },
    {
      key: 'actions',
      label: 'Investigate',
      render: (_, row) => (
        <button
          type="button"
          className="table-action-btn"
          onClick={(e) => {
            e.stopPropagation();
            navigate(`/invoices/${row.id}`);
          }}
        >
          <Eye size={16} />
          <span>Audit</span>
        </button>
      ),
    },
  ];

  return (
    <div className="risk-center-container">
      {/* Header */}
      <div className="risk-header-bar">
        <div>
          <h1 className="risk-title">Risk Center & Anomaly Detection</h1>
          <p className="risk-subtitle">
            Rule-based weighted fraud signals, duplicate invoice detection, and PO variance alerts
          </p>
        </div>
        <button
          type="button"
          className="refresh-btn"
          onClick={fetchRiskData}
          disabled={loading}
        >
          <RefreshCw size={16} className={loading ? 'spinning' : ''} />
          <span>Refresh Analysis</span>
        </button>
      </div>

      {/* KPI Cards */}
      <div className="risk-kpi-grid">
        <MetricCard
          title="Total Documents Audited"
          value={totalAudited}
          subtitle="Passed through 13 risk rules"
          icon={<ShieldCheck size={20} />}
          status="info"
        />
        <MetricCard
          title="High Risk Invoices"
          value={highCount}
          subtitle="Critical discrepancies or duplicates"
          icon={<ShieldAlert size={20} />}
          status={highCount > 0 ? 'error' : 'default'}
        />
        <MetricCard
          title="Medium Risk Warnings"
          value={medCount}
          subtitle="Minor line math or date flags"
          icon={<AlertTriangle size={20} />}
          status={medCount > 0 ? 'warning' : 'default'}
        />
        <MetricCard
          title="Clean Documents"
          value={lowCount}
          subtitle="Low exposure, eligible for fast-track"
          icon={<CheckCircle2 size={20} />}
          status="success"
        />
      </div>

      {/* Middle Grid: Risk Rules & Breakdown */}
      <div className="risk-analytics-row">
        {/* Pie Chart */}
        <div className="risk-card flex-1">
          <h2 className="risk-card-heading">Risk Distribution Breakdown</h2>
          <p className="risk-card-subheading">Overall portfolio exposure segmentation</p>
          {pieData.length === 0 ? (
            <EmptyState title="No Risk Records" description="Upload invoices to generate risk assessments." />
          ) : (
            <ResponsiveContainer width="100%" height={260}>
              <PieChart>
                <Pie
                  data={pieData}
                  cx="50%"
                  cy="50%"
                  innerRadius={60}
                  outerRadius={90}
                  paddingAngle={5}
                  dataKey="value"
                >
                  {pieData.map((entry, index) => (
                    <Cell key={`cell-${index}`} fill={entry.color} />
                  ))}
                </Pie>
                <Tooltip
                  formatter={(val, name) => [`${val} Invoices`, name]}
                  contentStyle={{ backgroundColor: '#FFFFFF', borderRadius: '8px', border: '1px solid #CBD5E1' }}
                />
                <Legend verticalAlign="bottom" height={36} />
              </PieChart>
            </ResponsiveContainer>
          )}
        </div>

        {/* Explainability Signal Table */}
        <div className="risk-card flex-2">
          <h2 className="risk-card-heading">Active Risk Signal Matrix (RS01 - RS13)</h2>
          <p className="risk-card-subheading">Pre-configured deterministic weights and triggers</p>
          <div className="signals-summary-list">
            <div className="signal-row">
              <span className="signal-id">RS04</span>
              <span className="signal-desc">Confirmed Duplicate (File Hash or Vendor + Inv# Match)</span>
              <span className="signal-weight high">+40 pts</span>
            </div>
            <div className="signal-row">
              <span className="signal-id">RS05</span>
              <span className="signal-desc">Possible Duplicate (Same Vendor + Same Total & Close Date)</span>
              <span className="signal-weight high">+20 pts</span>
            </div>
            <div className="signal-row">
              <span className="signal-id">RS06</span>
              <span className="signal-desc">PO Mismatch on Total Amount (Discrepancy detected)</span>
              <span className="signal-weight med">+15 pts</span>
            </div>
            <div className="signal-row">
              <span className="signal-id">RS01</span>
              <span className="signal-desc">Financial Validation Rule Failures (Line math / tax variance)</span>
              <span className="signal-weight med">+15 pts</span>
            </div>
            <div className="signal-row">
              <span className="signal-id">RS09</span>
              <span className="signal-desc">Low OCR Confidence Extraction (Score &lt; 0.70)</span>
              <span className="signal-weight med">+10 pts</span>
            </div>
            <div className="signal-row">
              <span className="signal-id">RS12</span>
              <span className="signal-desc">High Value Exposure Transaction (&gt; $50,000 threshold)</span>
              <span className="signal-weight low">+5 pts</span>
            </div>
          </div>
        </div>
      </div>

      {/* High Risk Invoices Table */}
      <div className="risk-table-card">
        <div className="table-header-box">
          <h2 className="table-heading">Flagged Invoices Requiring Investigation</h2>
          <p className="table-subheading">Invoices with calculated risk score &gt; 30</p>
        </div>
        <DataTable
          columns={columns}
          data={highRiskInvoices}
          loading={loading}
          searchable={true}
          searchPlaceholder="Search flagged invoices..."
          emptyMessage="No high-risk invoices detected. All documents passed automated compliance checks."
          emptyIcon={ShieldCheck}
          onRowClick={(row) => navigate(`/invoices/${row.id}`)}
          pagination={true}
        />
      </div>
    </div>
  );
}
