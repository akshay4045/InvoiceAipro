import React, { useState, useEffect, useCallback } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import {
  FileText,
  IndianRupee,
  Clock,
  CheckCircle2,
  AlertTriangle,
  TrendingUp,
  ShieldAlert,
  ArrowUpRight,
  RefreshCw,
  Building2,
  FileCheck,
  Calendar,
} from 'lucide-react';
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  PieChart,
  Pie,
  Cell,
  BarChart,
  Bar,
  Legend,
} from 'recharts';
import { dashboardApi, invoicesApi } from '../api/endpoints';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { MetricCard } from '../components/common/Card';
import StatusBadge from '../components/common/StatusBadge';
import LoadingSpinner from '../components/common/LoadingSpinner';
import EmptyState from '../components/common/EmptyState';
import './Dashboard.css';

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

const RISK_COLORS = {
  low: '#10B981',
  medium: '#F59E0B',
  high: '#EF4444',
};

export default function Dashboard() {
  const { user } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();

  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [metrics, setMetrics] = useState(null);
  const [volumeData, setVolumeData] = useState([]);
  const [riskData, setRiskData] = useState([]);
  const [vendorData, setVendorData] = useState([]);
  const [recentInvoices, setRecentInvoices] = useState([]);

  const fetchDashboardData = useCallback(async (isRefresh = false) => {
    if (isRefresh) setRefreshing(true);
    else setLoading(true);

    try {
      const [metricsRes, volumeRes, riskRes, vendorRes, invoicesRes] = await Promise.allSettled([
        dashboardApi.getMetrics(),
        dashboardApi.getVolumeOverTime({ days: 30 }),
        dashboardApi.getRiskDistribution(),
        dashboardApi.getVendorSummary(),
        invoicesApi.list({ limit: 6, page: 1 }),
      ]);

      if (metricsRes.status === 'fulfilled') {
        setMetrics(metricsRes.value);
      }
      if (volumeRes.status === 'fulfilled') {
        const rawVol = volumeRes.value;
        const formatted = Array.isArray(rawVol)
          ? rawVol.map((item) => ({
              date: item.date ? item.date.slice(5) : '',
              invoices: item.count || 0,
              amount: item.total || 0,
            }))
          : [];
        setVolumeData(formatted);
      }
      if (riskRes.status === 'fulfilled') {
        const rawRisk = riskRes.value;
        const pieArray = [
          { name: 'Low Risk', value: rawRisk?.low || 0, color: RISK_COLORS.low },
          { name: 'Medium Risk', value: rawRisk?.medium || 0, color: RISK_COLORS.medium },
          { name: 'High Risk', value: rawRisk?.high || 0, color: RISK_COLORS.high },
        ].filter((item) => item.value > 0);
        setRiskData(pieArray);
      }
      if (vendorRes.status === 'fulfilled') {
        const rawVendors = vendorRes.value;
        const formattedVendors = Array.isArray(rawVendors)
          ? rawVendors.slice(0, 5).map((v) => ({
              name: v.vendor_name || 'Unknown',
              total: v.total_amount || 0,
              count: v.invoice_count || 0,
            }))
          : [];
        setVendorData(formattedVendors);
      }
      if (invoicesRes.status === 'fulfilled') {
        const invData = invoicesRes.value;
        setRecentInvoices(invData?.items || invData || []);
      }
    } catch (err) {
      toast.error('Failed to load dashboard analytics data.', 'Error');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [toast]);

  useEffect(() => {
    fetchDashboardData();
  }, [fetchDashboardData]);

  if (loading) {
    return (
      <div className="dashboard-loading-container">
        <LoadingSpinner size="lg" message="Loading enterprise analytics dashboard..." />
      </div>
    );
  }

  const totalInvoices = metrics?.total_invoices ?? 0;
  const totalAmount = metrics?.total_invoice_amount ?? 0;
  const pendingReview = metrics?.pending_review_count ?? 0;
  const matchedCount = metrics?.matched_count ?? 0;
  const matchRate = totalInvoices > 0 ? Math.round((matchedCount / totalInvoices) * 100) : 0;

  return (
    <div className="dashboard-container">
      {/* Top Banner / Welcome */}
      <div className="dashboard-header-bar">
        <div>
          <h1 className="dashboard-title">Executive Finance & Risk Overview</h1>
          <p className="dashboard-subtitle">
            Real-time optical extraction, validation rules, PO reconciliation & fraud alerts
          </p>
        </div>
        <div className="dashboard-actions">
          <button
            type="button"
            className="refresh-btn"
            onClick={() => fetchDashboardData(true)}
            disabled={refreshing}
            title="Refresh dashboard data"
          >
            <RefreshCw size={16} className={refreshing ? 'spinning' : ''} />
            <span>Refresh</span>
          </button>
          <Link to="/invoices" className="primary-action-btn">
            <FileText size={16} />
            <span>Process Invoices</span>
          </Link>
        </div>
      </div>

      {/* KPI Metric Cards */}
      <div className="kpi-grid">
        <MetricCard
          title="Total Invoices"
          value={totalInvoices}
          subtitle="Processed to date"
          icon={<FileText size={22} />}
          status="info"
        />
        <MetricCard
          title="Total Invoiced Value"
          value={formatCurrency(totalAmount)}
          subtitle="All currency converted"
          icon={<IndianRupee size={22} />}
          status="success"
        />
        <MetricCard
          title="Pending Human Review"
          value={pendingReview}
          subtitle="Confidence / variance flags"
          icon={<Clock size={22} />}
          status={pendingReview > 0 ? 'warning' : 'default'}
        />
        <MetricCard
          title="2-Way Match Rate"
          value={`${matchRate}%`}
          subtitle={`${matchedCount} verified against POs`}
          icon={<CheckCircle2 size={22} />}
          status="primary"
        />
      </div>

      {/* Analytics Charts Section */}
      <div className="charts-grid">
        {/* Invoice Processing Volume */}
        <div className="chart-card">
          <div className="chart-header">
            <div>
              <h2 className="chart-title">Invoice Processing Volume (30 Days)</h2>
              <p className="chart-subtitle">Daily intake and total currency throughput</p>
            </div>
            <div className="chart-tag">Daily Trend</div>
          </div>
          <div className="chart-body">
            {volumeData.length === 0 ? (
              <EmptyState
                title="No Trend Data"
                description="Upload invoices to view daily processing throughput over time."
              />
            ) : (
              <ResponsiveContainer width="100%" height={260}>
                <AreaChart data={volumeData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                  <defs>
                    <linearGradient id="volumeGradient" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#4F46E5" stopOpacity={0.4} />
                      <stop offset="95%" stopColor="#4F46E5" stopOpacity={0.0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E2E8F0" />
                  <XAxis dataKey="date" tick={{ fontSize: 12, fill: '#64748B' }} />
                  <YAxis tick={{ fontSize: 12, fill: '#64748B' }} />
                  <Tooltip
                    formatter={(val, name) => [
                      name === 'amount' ? formatCurrency(val) : val,
                      name === 'amount' ? 'Total Value' : 'Invoices',
                    ]}
                    contentStyle={{
                      backgroundColor: '#FFFFFF',
                      borderRadius: '8px',
                      border: '1px solid #CBD5E1',
                      boxShadow: '0 4px 6px -1px rgba(0,0,0,0.1)',
                    }}
                  />
                  <Area
                    type="monotone"
                    dataKey="invoices"
                    stroke="#4F46E5"
                    strokeWidth={2}
                    fillOpacity={1}
                    fill="url(#volumeGradient)"
                  />
                </AreaChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        {/* Risk Distribution Breakdown */}
        <div className="chart-card">
          <div className="chart-header">
            <div>
              <h2 className="chart-title">Portfolio Risk Profile</h2>
              <p className="chart-subtitle">Calculated vendor and invoice risk categorization</p>
            </div>
            <div className="chart-tag">13 Rule Weights</div>
          </div>
          <div className="chart-body risk-pie-body">
            {riskData.length === 0 ? (
              <EmptyState
                title="No Risk Signals"
                description="Processed invoices will automatically populate the risk distribution."
              />
            ) : (
              <div className="pie-wrapper">
                <ResponsiveContainer width="100%" height={260}>
                  <PieChart>
                    <Pie
                      data={riskData}
                      cx="50%"
                      cy="50%"
                      innerRadius={65}
                      outerRadius={95}
                      paddingAngle={4}
                      dataKey="value"
                    >
                      {riskData.map((entry, index) => (
                        <Cell key={`cell-${index}`} fill={entry.color} />
                      ))}
                    </Pie>
                    <Tooltip
                      formatter={(val, name) => [`${val} Documents`, name]}
                      contentStyle={{
                        backgroundColor: '#FFFFFF',
                        borderRadius: '8px',
                        border: '1px solid #CBD5E1',
                      }}
                    />
                    <Legend verticalAlign="bottom" height={36} />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Top Vendors & Recent Invoices Section */}
      <div className="bottom-grid">
        {/* Top Vendors Chart */}
        <div className="dashboard-card flex-1">
          <div className="card-header-row">
            <div>
              <h2 className="card-heading">Top Vendors by Spend</h2>
              <p className="card-subheading">Highest aggregate invoice value</p>
            </div>
            <Link to="/vendors" className="card-header-link">
              <span>View All</span>
              <ArrowUpRight size={14} />
            </Link>
          </div>
          <div className="card-content-area">
            {vendorData.length === 0 ? (
              <EmptyState
                title="No Vendor Activity"
                description="Vendor spend metrics will show as invoices are verified."
              />
            ) : (
              <ResponsiveContainer width="100%" height={220}>
                <BarChart data={vendorData} layout="vertical" margin={{ top: 5, right: 20, left: 20, bottom: 5 }}>
                  <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#E2E8F0" />
                  <XAxis type="number" tickFormatter={(v) => `$${v / 1000}k`} tick={{ fontSize: 11, fill: '#64748B' }} />
                  <YAxis dataKey="name" type="category" width={90} tick={{ fontSize: 11, fill: '#1E293B' }} />
                  <Tooltip
                    formatter={(val) => [formatCurrency(val), 'Total Spend']}
                    contentStyle={{ backgroundColor: '#FFFFFF', borderRadius: '8px', border: '1px solid #CBD5E1' }}
                  />
                  <Bar dataKey="total" fill="#6366F1" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        {/* Recent Invoices Table */}
        <div className="dashboard-card flex-2">
          <div className="card-header-row">
            <div>
              <h2 className="card-heading">Recent Invoices</h2>
              <p className="card-subheading">Latest document extractions awaiting action</p>
            </div>
            <Link to="/invoices" className="card-header-link">
              <span>View Queue</span>
              <ArrowUpRight size={14} />
            </Link>
          </div>
          <div className="card-content-area">
            {recentInvoices.length === 0 ? (
              <EmptyState
                title="No Invoices Yet"
                description="Upload your first invoice or purchase order to begin processing."
              />
            ) : (
              <div className="recent-table-wrapper">
                <table className="recent-invoices-table">
                  <thead>
                    <tr>
                      <th>Invoice #</th>
                      <th>Vendor</th>
                      <th>Date</th>
                      <th>Total</th>
                      <th>Status</th>
                      <th>Risk</th>
                    </tr>
                  </thead>
                  <tbody>
                    {recentInvoices.map((inv) => (
                      <tr
                        key={inv.id}
                        className="clickable-row"
                        onClick={() => navigate(`/invoices/${inv.id}`)}
                      >
                        <td className="bold-cell">{inv.invoice_number || 'PENDING'}</td>
                        <td className="vendor-cell">{inv.vendor_name || 'Unassigned'}</td>
                        <td className="date-cell">{formatDate(inv.invoice_date)}</td>
                        <td className="amount-cell">{formatCurrency(inv.total_amount, inv.currency)}</td>
                        <td>
                          <StatusBadge status={inv.status} />
                        </td>
                        <td>
                          <StatusBadge status={inv.risk_level || 'low'} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
