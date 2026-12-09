import React, { useState, useEffect, useCallback } from 'react';
import { useSearchParams, Link } from 'react-router-dom';
import {
  GitCompare,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  HelpCircle,
  Search,
  RefreshCw,
  ArrowRight,
  FileText,
  ShoppingCart,
  Percent,
} from 'lucide-react';
import { invoicesApi, purchaseOrdersApi } from '../api/endpoints';
import { useToast } from '../context/ToastContext';
import StatusBadge from '../components/common/StatusBadge';
import LoadingSpinner from '../components/common/LoadingSpinner';
import EmptyState from '../components/common/EmptyState';
import './POMatching.css';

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

export default function POMatching() {
  const [searchParams, setSearchParams] = useSearchParams();
  const invoiceIdParam = searchParams.get('invoiceId');
  const toast = useToast();

  const [invoices, setInvoices] = useState([]);
  const [selectedInvoiceId, setSelectedInvoiceId] = useState(invoiceIdParam || '');
  const [matchingData, setMatchingData] = useState(null);
  const [loadingList, setLoadingList] = useState(true);
  const [loadingMatch, setLoadingMatch] = useState(false);

  useEffect(() => {
    async function loadInvoices() {
      setLoadingList(true);
      try {
        const res = await invoicesApi.list({ limit: 100 });
        const list = res?.items || res || [];
        setInvoices(list);
        if (!selectedInvoiceId && list.length > 0) {
          setSelectedInvoiceId(list[0].id);
        }
      } catch (err) {
        toast.error('Failed to load invoices list.', 'Error');
      } finally {
        setLoadingList(false);
      }
    }
    loadInvoices();
  }, [toast]);

  const loadMatching = useCallback(async (invId) => {
    if (!invId) return;
    setLoadingMatch(true);
    try {
      const data = await invoicesApi.getMatching(invId);
      setMatchingData(data);
    } catch (err) {
      toast.error('Failed to fetch PO reconciliation details.', 'Reconciliation Error');
      setMatchingData(null);
    } finally {
      setLoadingMatch(false);
    }
  }, [toast]);

  useEffect(() => {
    if (selectedInvoiceId) {
      setSearchParams({ invoiceId: selectedInvoiceId });
      loadMatching(selectedInvoiceId);
    }
  }, [selectedInvoiceId, loadMatching, setSearchParams]);

  const currentInvoice = invoices.find((inv) => inv.id === selectedInvoiceId);

  const getStatusBadge = (status) => {
    const s = String(status || '').toUpperCase();
    if (s === 'MATCH' || s === 'PASS') {
      return <span className="match-tag match"><CheckCircle2 size={14} /> MATCH</span>;
    }
    if (s === 'MISMATCH' || s === 'FAIL') {
      return <span className="match-tag mismatch"><XCircle size={14} /> MISMATCH</span>;
    }
    if (s === 'REVIEW' || s === 'PARTIAL') {
      return <span className="match-tag review"><AlertTriangle size={14} /> REVIEW</span>;
    }
    return <span className="match-tag na"><HelpCircle size={14} /> N/A</span>;
  };

  return (
    <div className="matching-container">
      {/* Page Header */}
      <div className="matching-header-bar">
        <div>
          <h1 className="matching-title">Automated PO-to-Invoice 2-Way Matching</h1>
          <p className="matching-subtitle">
            Heuristic header-level and token-similarity line-item reconciliation engine
          </p>
        </div>
      </div>

      {/* Selector Card */}
      <div className="selector-card">
        <label htmlFor="invoice-select" className="selector-label">
          Select Invoice for PO Reconciliation:
        </label>
        <div className="selector-controls">
          <select
            id="invoice-select"
            value={selectedInvoiceId}
            onChange={(e) => setSelectedInvoiceId(e.target.value)}
            className="invoice-dropdown"
            disabled={loadingList}
          >
            {invoices.length === 0 ? (
              <option value="">No invoices available</option>
            ) : (
              invoices.map((inv) => (
                <option key={inv.id} value={inv.id}>
                  {inv.invoice_number || 'PENDING'} — {inv.vendor_name || 'Vendor'} (PO: {inv.po_reference || 'None'}) — {formatCurrency(inv.total_amount, inv.currency)}
                </option>
              ))
            )}
          </select>
          <button
            type="button"
            className="refresh-btn"
            onClick={() => loadMatching(selectedInvoiceId)}
            disabled={!selectedInvoiceId || loadingMatch}
          >
            <RefreshCw size={16} className={loadingMatch ? 'spinning' : ''} />
            <span>Re-match</span>
          </button>
        </div>
      </div>

      {loadingMatch ? (
        <div className="matching-loading">
          <LoadingSpinner size="lg" message="Computing 2-way match against baseline Purchase Order..." />
        </div>
      ) : !matchingData || matchingData.overall_status === 'NOT_AVAILABLE' ? (
        <div className="no-match-card">
          <EmptyState
            title="PO Baseline Not Linked"
            description={
              currentInvoice?.po_reference
                ? `Invoice references PO "${currentInvoice.po_reference}", but no corresponding purchase order was found in the database. Please upload PO "${currentInvoice.po_reference}" first.`
                : 'This invoice does not contain a detected PO reference. You can edit the invoice details to add a PO reference or upload the corresponding purchase order.'
            }
            action={
              <Link to="/purchase-orders" className="primary-action-btn">
                <ShoppingCart size={16} />
                <span>Upload Purchase Order</span>
              </Link>
            }
          />
        </div>
      ) : (
        <div className="match-results-layout">
          {/* Match Score Banner */}
          <div className="match-score-card">
            <div className="score-main">
              <div className="score-circle-wrapper">
                <div
                  className={`score-circle ${
                    matchingData.match_score >= 80 ? 'high' : matchingData.match_score >= 50 ? 'medium' : 'low'
                  }`}
                >
                  <span className="score-number">{matchingData.match_score ?? 0}</span>
                  <span className="score-percent">%</span>
                </div>
              </div>
              <div className="score-details">
                <div className="score-title-row">
                  <span className="score-title">Overall Reconciliation Result:</span>
                  {getStatusBadge(matchingData.overall_status)}
                </div>
                <p className="score-explanation">
                  {matchingData.summary ||
                    'Reconciliation algorithm performed fuzzy token matching and numerical difference analysis.'}
                </p>
              </div>
            </div>
          </div>

          {/* Header Field Comparison */}
          <div className="comparison-card">
            <h2 className="comparison-card-title">Header-Level Discrepancy Matrix</h2>
            <div className="comparison-table-wrapper">
              <table className="comparison-table">
                <thead>
                  <tr>
                    <th>Field</th>
                    <th>Purchase Order Baseline</th>
                    <th>Extracted Invoice Value</th>
                    <th>Variance / Diff</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {(matchingData.header_comparisons || []).map((hc, idx) => (
                    <tr key={idx}>
                      <td className="field-name-cell">{hc.field_name}</td>
                      <td className="baseline-cell">{hc.po_value || '—'}</td>
                      <td className="extracted-cell">{hc.invoice_value || '—'}</td>
                      <td className="diff-cell">{hc.difference || '—'}</td>
                      <td>{getStatusBadge(hc.match_status)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Line Item Comparison */}
          <div className="comparison-card">
            <h2 className="comparison-card-title">Line-Item Token Matching & Price Variance</h2>
            {matchingData.item_comparisons && matchingData.item_comparisons.length > 0 ? (
              <div className="comparison-table-wrapper">
                <table className="comparison-table">
                  <thead>
                    <tr>
                      <th>PO Item Description</th>
                      <th>Invoice Item Description</th>
                      <th>Similarity</th>
                      <th>Qty Match</th>
                      <th>Price Match</th>
                      <th>Amount Match</th>
                      <th>Overall Item Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {matchingData.item_comparisons.map((item, idx) => (
                      <tr key={idx}>
                        <td className="item-desc-cell">{item.po_item?.description || '—'}</td>
                        <td className="item-desc-cell">{item.invoice_item?.description || '—'}</td>
                        <td>
                          <span className="sim-badge">
                            {Math.round((item.description_similarity || 0) * 100)}%
                          </span>
                        </td>
                        <td>{getStatusBadge(item.qty_match ? 'MATCH' : 'MISMATCH')}</td>
                        <td>{getStatusBadge(item.price_match ? 'MATCH' : 'MISMATCH')}</td>
                        <td>{getStatusBadge(item.amount_match ? 'MATCH' : 'MISMATCH')}</td>
                        <td>{getStatusBadge(item.overall_status)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="no-items-matched">No individual line items were aligned between documents.</p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
