import React, { useState, useEffect, useCallback } from 'react';
import {
  BarChart3,
  Building2,
  DollarSign,
  ShieldAlert,
  Percent,
  RefreshCw,
  TrendingUp,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  PieChart,
  Pie,
  Cell,
  Legend,
} from 'recharts';
import { dashboardApi, vendorsApi } from '../api/endpoints';
import { useToast } from '../context/ToastContext';
import { MetricCard } from '../components/common/Card';
import LoadingSpinner from '../components/common/LoadingSpinner';
import EmptyState from '../components/common/EmptyState';
import './VendorAnalytics.css';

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

const RISK_COLORS = ['#10B981', '#F59E0B', '#EF4444'];

export default function VendorAnalytics() {
  const toast = useToast();
  const [loading, setLoading] = useState(true);
  const [vendorSummary, setVendorSummary] = useState([]);
  const [riskDistribution, setRiskDistribution] = useState(null);

  const fetchData = useCallback(async () => {
    setLoading(true);
    try {
      const [vendorRes, riskRes] = await Promise.allSettled([
        dashboardApi.getVendorSummary(),
        dashboardApi.getRiskDistribution(),
      ]);

      if (vendorRes.status === 'fulfilled') {
        const raw = vendorRes.value;
        setVendorSummary(Array.isArray(raw) ? raw : []);
      }
      if (riskRes.status === 'fulfilled') {
        setRiskDistribution(riskRes.value);
      }
    } catch (err) {
      toast.error('Failed to load vendor risk analytics data.', 'Error');
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  if (loading) {
    return (
      <div className="analytics-loading">
        <LoadingSpinner size="lg" message="Compiling supplier risk and exposure models..." />
      </div>
    );
  }

  const totalVendors = vendorSummary.length;
  const totalSpend = vendorSummary.reduce((acc, v) => acc + (Number(v.total_amount) || 0), 0);
  const avgRisk =
    totalVendors > 0
      ? Math.round(vendorSummary.reduce((acc, v) => acc + (Number(v.avg_risk) || 0), 0) / totalVendors)
      : 0;

  const spendChartData = [...vendorSummary]
    .sort((a, b) => (b.total_amount || 0) - (a.total_amount || 0))
    .slice(0, 7)
    .map((v) => ({
      name: v.vendor_name || 'Unknown',
      spend: v.total_amount || 0,
      count: v.invoice_count || 0,
    }));

  const riskPieData = [
    { name: 'Low Risk', value: riskDistribution?.low || 0, color: '#10B981' },
    { name: 'Medium Risk', value: riskDistribution?.medium || 0, color: '#F59E0B' },
    { name: 'High Risk', value: riskDistribution?.high || 0, color: '#EF4444' },
  ].filter((d) => d.value > 0);

  return (
    <div className="analytics-container">
      {/* Header */}
      <div className="analytics-header-bar">
        <div>
          <h1 className="analytics-title">Vendor Risk Analytics & Concentration</h1>
          <p className="analytics-subtitle">
            Supplier exposure analysis, payment trends, and historical risk assessments
          </p>
        </div>
        <button
          type="button"
          className="refresh-btn"
          onClick={fetchData}
          disabled={loading}
        >
          <RefreshCw size={16} className={loading ? 'spinning' : ''} />
          <span>Refresh Analytics</span>
        </button>
      </div>

      {/* KPI Cards */}
      <div className="analytics-kpi-grid">
        <MetricCard
          title="Monitored Suppliers"
          value={totalVendors}
          subtitle="Entities under automated audit"
          icon={<Building2 size={20} />}
          status="primary"
        />
        <MetricCard
          title="Aggregate Volume"
          value={formatCurrency(totalSpend)}
          subtitle="Total spend exposure"
          icon={<DollarSign size={20} />}
          status="success"
        />
        <MetricCard
          title="Average Portfolio Risk"
          value={`${avgRisk}/100`}
          subtitle="Weighted across all invoices"
          icon={<Percent size={20} />}
          status={avgRisk > 40 ? 'warning' : 'info'}
        />
      </div>

      {/* Charts Grid */}
      <div className="analytics-charts-grid">
        {/* Top Spend Concentration */}
        <div className="analytics-chart-card">
          <div className="chart-title-box">
            <h2 className="chart-heading">Top Supplier Spend Concentration</h2>
            <p className="chart-desc">Vendors accounting for the greatest cumulative cash outflow</p>
          </div>
          {spendChartData.length === 0 ? (
            <EmptyState title="No Spend Data" description="Process invoices to view spend concentration." />
          ) : (
            <ResponsiveContainer width="100%" height={300}>
              <BarChart data={spendChartData} layout="vertical" margin={{ top: 10, right: 30, left: 20, bottom: 5 }}>
                <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#E2E8F0" />
                <XAxis type="number" tickFormatter={(v) => `$${v / 1000}k`} tick={{ fontSize: 11, fill: '#64748B' }} />
                <YAxis dataKey="name" type="category" width={110} tick={{ fontSize: 11, fill: '#1E293B' }} />
                <Tooltip
                  formatter={(val) => [formatCurrency(val), 'Cumulative Spend']}
                  contentStyle={{ backgroundColor: '#FFFFFF', borderRadius: '8px', border: '1px solid #CBD5E1' }}
                />
                <Bar dataKey="spend" fill="#4F46E5" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>

        {/* Risk Distribution */}
        <div className="analytics-chart-card">
          <div className="chart-title-box">
            <h2 className="chart-heading">Vendor Risk Categorization</h2>
            <p className="chart-desc">Distribution across low, medium, and high threat tiers</p>
          </div>
          {riskPieData.length === 0 ? (
            <EmptyState title="No Risk Ratings" description="Risk scoring will populate as invoices are analyzed." />
          ) : (
            <ResponsiveContainer width="100%" height={300}>
              <PieChart>
                <Pie
                  data={riskPieData}
                  cx="50%"
                  cy="50%"
                  innerRadius={70}
                  outerRadius={100}
                  paddingAngle={5}
                  dataKey="value"
                >
                  {riskPieData.map((entry, index) => (
                    <Cell key={`cell-${index}`} fill={entry.color} />
                  ))}
                </Pie>
                <Tooltip
                  formatter={(val, name) => [`${val} Entities`, name]}
                  contentStyle={{ backgroundColor: '#FFFFFF', borderRadius: '8px', border: '1px solid #CBD5E1' }}
                />
                <Legend verticalAlign="bottom" height={36} />
              </PieChart>
            </ResponsiveContainer>
          )}
        </div>
      </div>
    </div>
  );
}
