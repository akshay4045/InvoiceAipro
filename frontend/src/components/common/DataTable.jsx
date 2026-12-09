import React, { useState, useMemo } from 'react';
import {
  Search,
  X,
  ChevronUp,
  ChevronDown,
  ChevronsUpDown,
  ChevronLeft,
  ChevronRight,
} from 'lucide-react';
import EmptyState from './EmptyState';
import './DataTable.css';

export default function DataTable({
  columns = [],
  data = [],
  loading = false,
  emptyTitle = 'No records found',
  emptyMessage = 'There is currently no data matching your criteria.',
  emptyIcon,
  onRowClick = null,
  searchable = true,
  searchPlaceholder = 'Search records...',
  pagination = true,
  defaultPageSize = 10,
  defaultSortKey = null,
  defaultSortDirection = 'asc',
  actions = null,
  className = '',
  striped = true,
}) {
  const [searchTerm, setSearchTerm] = useState('');
  const [sortConfig, setSortConfig] = useState({
    key: defaultSortKey,
    direction: defaultSortDirection,
  });
  const [currentPage, setCurrentPage] = useState(1);
  const [pageSize, setPageSize] = useState(defaultPageSize);

  // Filter rows based on search query across all column values
  const filteredData = useMemo(() => {
    if (!Array.isArray(data)) return [];
    if (!searchTerm.trim()) return data;

    const term = searchTerm.toLowerCase().trim();
    return data.filter((row) => {
      return columns.some((col) => {
        const val = row[col.key];
        if (val === null || val === undefined) return false;
        return String(val).toLowerCase().includes(term);
      });
    });
  }, [data, columns, searchTerm]);

  // Sort rows based on active sort column
  const sortedData = useMemo(() => {
    if (!sortConfig.key) return filteredData;

    return [...filteredData].sort((a, b) => {
      const aVal = a[sortConfig.key];
      const bVal = b[sortConfig.key];

      if (aVal === bVal) return 0;
      if (aVal === null || aVal === undefined) return 1;
      if (bVal === null || bVal === undefined) return -1;

      // Number comparison
      if (typeof aVal === 'number' && typeof bVal === 'number') {
        return sortConfig.direction === 'asc' ? aVal - bVal : bVal - aVal;
      }

      // Date or String comparison
      const aDate = Date.parse(aVal);
      const bDate = Date.parse(bVal);
      if (!isNaN(aDate) && !isNaN(bDate) && typeof aVal !== 'boolean' && typeof bVal !== 'boolean') {
        return sortConfig.direction === 'asc' ? aDate - bDate : bDate - aDate;
      }

      const aStr = String(aVal).toLowerCase();
      const bStr = String(bVal).toLowerCase();
      const comp = aStr.localeCompare(bStr);
      return sortConfig.direction === 'asc' ? comp : -comp;
    });
  }, [filteredData, sortConfig]);

  // Pagination calculation
  const totalItems = sortedData.length;
  const isPaginationEnabled = pagination && totalItems > 0;
  const totalPages = isPaginationEnabled ? Math.ceil(totalItems / pageSize) : 1;

  // Ensure current page remains within valid bounds
  const validCurrentPage = Math.min(Math.max(1, currentPage), totalPages || 1);

  const paginatedData = useMemo(() => {
    if (!isPaginationEnabled) return sortedData;
    const startIndex = (validCurrentPage - 1) * pageSize;
    return sortedData.slice(startIndex, startIndex + pageSize);
  }, [sortedData, isPaginationEnabled, validCurrentPage, pageSize]);

  const handleSort = (key, sortable = true) => {
    if (!sortable) return;
    setSortConfig((prev) => {
      if (prev.key === key) {
        return {
          key,
          direction: prev.direction === 'asc' ? 'desc' : 'asc',
        };
      }
      return { key, direction: 'asc' };
    });
  };

  const handlePageChange = (newPage) => {
    if (newPage >= 1 && newPage <= totalPages) {
      setCurrentPage(newPage);
    }
  };

  // Generate pagination buttons array (with ellipsis for large page counts)
  const getPageNumbers = () => {
    if (totalPages <= 7) {
      return Array.from({ length: totalPages }, (_, i) => i + 1);
    }

    if (validCurrentPage <= 4) {
      return [1, 2, 3, 4, 5, '...', totalPages];
    }

    if (validCurrentPage >= totalPages - 3) {
      return [1, '...', totalPages - 4, totalPages - 3, totalPages - 2, totalPages - 1, totalPages];
    }

    return [
      1,
      '...',
      validCurrentPage - 1,
      validCurrentPage,
      validCurrentPage + 1,
      '...',
      totalPages,
    ];
  };

  const startEntry = totalItems === 0 ? 0 : (validCurrentPage - 1) * pageSize + 1;
  const endEntry = Math.min(validCurrentPage * pageSize, totalItems);

  return (
    <div className={`data-table-container ${className}`}>
      {/* Top Toolbar (Search and Actions) */}
      {(searchable || actions) && (
        <div className="data-table-toolbar">
          {searchable && (
            <div className="data-table-search-wrap">
              <Search size={16} className="data-table-search-icon" />
              <input
                type="text"
                className="data-table-search-input"
                placeholder={searchPlaceholder}
                value={searchTerm}
                onChange={(e) => {
                  setSearchTerm(e.target.value);
                  setCurrentPage(1);
                }}
              />
              {searchTerm && (
                <button
                  type="button"
                  className="data-table-search-clear"
                  onClick={() => {
                    setSearchTerm('');
                    setCurrentPage(1);
                  }}
                  aria-label="Clear search"
                >
                  <X size={14} />
                </button>
              )}
            </div>
          )}

          {actions && <div className="data-table-actions">{actions}</div>}
        </div>
      )}

      {/* Table responsive scroll wrapper */}
      <div className="data-table-wrapper">
        <table className={`data-table ${striped ? 'data-table-striped' : ''}`}>
          <thead>
            <tr>
              {columns.map((col) => {
                const isSorted = sortConfig.key === col.key;
                const canSort = col.sortable !== false;

                return (
                  <th
                    key={col.key}
                    style={{ width: col.width || 'auto', textAlign: col.align || 'left' }}
                    className={canSort ? 'th-sortable' : ''}
                    onClick={() => canSort && handleSort(col.key, canSort)}
                  >
                    <div
                      className="th-content"
                      style={{
                        justifyContent:
                          col.align === 'right'
                            ? 'flex-end'
                            : col.align === 'center'
                            ? 'center'
                            : 'flex-start',
                      }}
                    >
                      <span>{col.label}</span>
                      {canSort && (
                        <span className="sort-icon-wrap">
                          {isSorted ? (
                            sortConfig.direction === 'asc' ? (
                              <ChevronUp size={14} className="sort-icon active" />
                            ) : (
                              <ChevronDown size={14} className="sort-icon active" />
                            )
                          ) : (
                            <ChevronsUpDown size={14} className="sort-icon inactive" />
                          )}
                        </span>
                      )}
                    </div>
                  </th>
                );
              })}
            </tr>
          </thead>

          <tbody>
            {loading ? (
              // Loading Skeleton Rows
              Array.from({ length: pageSize || 5 }).map((_, rowIndex) => (
                <tr key={`skeleton-${rowIndex}`} className="skeleton-row">
                  {columns.map((col, colIndex) => (
                    <td key={`skeleton-col-${colIndex}`} style={{ textAlign: col.align || 'left' }}>
                      <div
                        className="skeleton-bar"
                        style={{
                          width: `${Math.floor(55 + ((colIndex * 19 + rowIndex * 13) % 40))}%`,
                        }}
                      />
                    </td>
                  ))}
                </tr>
              ))
            ) : paginatedData.length === 0 ? (
              // Empty State
              <tr>
                <td colSpan={columns.length} className="data-table-empty-cell">
                  <EmptyState
                    icon={emptyIcon}
                    title={emptyTitle}
                    description={
                      searchTerm
                        ? `No records found matching "${searchTerm}". Try a different keyword.`
                        : emptyMessage
                    }
                  />
                </td>
              </tr>
            ) : (
              // Data Rows
              paginatedData.map((row, rowIndex) => {
                const rowKey = row.id || row.key || rowIndex;
                return (
                  <tr
                    key={rowKey}
                    onClick={() => onRowClick && onRowClick(row)}
                    className={onRowClick ? 'clickable-row' : ''}
                  >
                    {columns.map((col) => {
                      const cellValue = row[col.key];
                      return (
                        <td
                          key={col.key}
                          style={{
                            textAlign: col.align || 'left',
                            width: col.width || 'auto',
                          }}
                        >
                          {col.render ? col.render(cellValue, row, rowIndex) : cellValue ?? '—'}
                        </td>
                      );
                    })}
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      {/* Pagination Footer */}
      {isPaginationEnabled && !loading && (
        <div className="data-table-pagination">
          <div className="pagination-info">
            Showing <span className="font-semibold">{startEntry}</span> to{' '}
            <span className="font-semibold">{endEntry}</span> of{' '}
            <span className="font-semibold">{totalItems}</span> entries
          </div>

          <div className="pagination-controls">
            {/* Page Size Selector */}
            <div className="page-size-selector">
              <span>Per page:</span>
              <select
                value={pageSize}
                onChange={(e) => {
                  setPageSize(Number(e.target.value));
                  setCurrentPage(1);
                }}
                className="page-size-select"
              >
                <option value={10}>10</option>
                <option value={25}>25</option>
                <option value={50}>50</option>
                <option value={100}>100</option>
              </select>
            </div>

            {/* Pagination Navigation */}
            <div className="pagination-buttons">
              <button
                type="button"
                className="pagination-btn"
                onClick={() => handlePageChange(validCurrentPage - 1)}
                disabled={validCurrentPage <= 1}
                aria-label="Previous page"
              >
                <ChevronLeft size={16} />
              </button>

              {getPageNumbers().map((pageNum, idx) => {
                if (pageNum === '...') {
                  return (
                    <span key={`dots-${idx}`} className="pagination-ellipsis">
                      ...
                    </span>
                  );
                }

                return (
                  <button
                    key={pageNum}
                    type="button"
                    className={`pagination-btn pagination-num ${
                      validCurrentPage === pageNum ? 'active' : ''
                    }`}
                    onClick={() => handlePageChange(pageNum)}
                  >
                    {pageNum}
                  </button>
                );
              })}

              <button
                type="button"
                className="pagination-btn"
                onClick={() => handlePageChange(validCurrentPage + 1)}
                disabled={validCurrentPage >= totalPages}
                aria-label="Next page"
              >
                <ChevronRight size={16} />
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
