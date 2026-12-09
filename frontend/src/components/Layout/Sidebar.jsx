import React from 'react';
import { NavLink } from 'react-router-dom';
import {
  FileText,
  LayoutDashboard,
  ShoppingCart,
  ClipboardCheck,
  GitCompare,
  Building2,
  BarChart3,
  ShieldAlert,
  FileBarChart,
  ScrollText,
  Settings,
  LogOut,
  X,
} from 'lucide-react';
import './Sidebar.css';

const NAV_SECTIONS = [
  {
    label: 'OVERVIEW',
    items: [
      {
        label: 'Dashboard',
        to: '/dashboard',
        icon: LayoutDashboard,
        end: true,
      },
    ],
  },
  {
    label: 'DOCUMENTS',
    items: [
      {
        label: 'Purchase Orders',
        to: '/purchase-orders',
        icon: ShoppingCart,
      },
      {
        label: 'Invoices',
        to: '/invoices',
        icon: FileText,
        end: true,
      },
      {
        label: 'Invoice Review',
        to: '/invoices/review',
        icon: ClipboardCheck,
      },
    ],
  },
  {
    label: 'PROCESSING',
    items: [
      {
        label: 'PO Matching',
        to: '/po-matching',
        icon: GitCompare,
      },
    ],
  },
  {
    label: 'ANALYTICS',
    items: [
      {
        label: 'Vendors',
        to: '/vendors',
        icon: Building2,
        end: true,
      },
      {
        label: 'Vendor Analytics',
        to: '/vendor-analytics',
        icon: BarChart3,
      },
      {
        label: 'Risk Center',
        to: '/risk-center',
        icon: ShieldAlert,
      },
    ],
  },
  {
    label: 'ADMINISTRATION',
    items: [
      {
        label: 'Reports',
        to: '/reports',
        icon: FileBarChart,
      },
      {
        label: 'Audit Logs',
        to: '/audit-logs',
        icon: ScrollText,
      },
      {
        label: 'Settings',
        to: '/settings',
        icon: Settings,
      },
    ],
  },
];

function getInitials(user) {
  if (!user) return 'U';
  const name = user.full_name || user.name || (user.email ? user.email.split('@')[0] : '');
  if (!name) return 'U';
  const parts = name.trim().split(/\s+/);
  if (parts.length >= 2) {
    return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  }
  return name.slice(0, 2).toUpperCase();
}

export default function Sidebar({ isOpen = false, onToggle, user, onLogout }) {
  const initials = getInitials(user);
  const displayName = user?.full_name || user?.name || user?.email || 'Finance Specialist';
  const displayRole = user?.role || 'Finance Admin';

  const handleNavClick = () => {
    // If mobile drawer is open, close it upon navigation
    if (isOpen && onToggle) {
      onToggle(false);
    }
  };

  return (
    <>
      {/* Mobile backdrop */}
      <div
        className={`sidebar-backdrop ${isOpen ? 'sidebar-backdrop-visible' : ''}`}
        onClick={() => onToggle && onToggle(false)}
        aria-hidden="true"
      />

      <aside className={`sidebar-container ${isOpen ? 'sidebar-open' : ''}`}>
        {/* Brand / Logo header */}
        <div className="sidebar-brand">
          <div className="sidebar-logo-icon">
            <FileText size={20} />
          </div>
          <div className="sidebar-brand-text">
            <span className="sidebar-brand-title">InvoiceAI</span>
            <span className="sidebar-brand-badge">PRO</span>
          </div>
          {onToggle && (
            <button
              type="button"
              className="sidebar-close-btn"
              onClick={() => onToggle(false)}
              aria-label="Close sidebar"
            >
              <X size={20} />
            </button>
          )}
        </div>

        {/* Navigation Sections */}
        <nav className="sidebar-nav" aria-label="Main navigation">
          {NAV_SECTIONS.map((section) => (
            <div key={section.label} className="sidebar-section">
              <span className="sidebar-section-title">{section.label}</span>
              <ul className="sidebar-menu-list">
                {section.items.map((item) => {
                  const Icon = item.icon;
                  return (
                    <li key={item.to} className="sidebar-menu-item">
                      <NavLink
                        to={item.to}
                        end={item.end}
                        onClick={handleNavClick}
                        className={({ isActive }) =>
                          `sidebar-nav-link ${isActive ? 'sidebar-nav-link-active' : ''}`
                        }
                      >
                        <Icon size={18} className="sidebar-nav-icon" />
                        <span className="sidebar-nav-label">{item.label}</span>
                      </NavLink>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </nav>

        {/* User profile footer */}
        <div className="sidebar-user-footer">
          <div className="sidebar-user-info">
            <div className="sidebar-user-avatar" title={displayName}>
              {initials}
            </div>
            <div className="sidebar-user-details">
              <span className="sidebar-user-name" title={displayName}>
                {displayName}
              </span>
              <span className="sidebar-user-role" title={displayRole}>
                {displayRole}
              </span>
            </div>
          </div>
          {onLogout && (
            <button
              type="button"
              className="sidebar-logout-btn"
              onClick={onLogout}
              title="Log out"
              aria-label="Log out"
            >
              <LogOut size={18} />
            </button>
          )}
        </div>
      </aside>
    </>
  );
}
