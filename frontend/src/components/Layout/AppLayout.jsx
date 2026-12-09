import React, { useState, useEffect } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import Sidebar from './Sidebar';
import Header from './Header';
import { useAuth } from '../../context/AuthContext';
import './AppLayout.css';

const ROUTE_TITLES = {
  '/': 'Dashboard',
  '/dashboard': 'Dashboard',
  '/purchase-orders': 'Purchase Orders',
  '/invoices': 'Invoices',
  '/invoices/review': 'Invoice Review',
  '/po-matching': 'PO Matching & Reconciliation',
  '/vendors': 'Vendors Directory',
  '/vendor-analytics': 'Vendor Analytics & Spend',
  '/risk-center': 'Risk Assessment Center',
  '/reports': 'Financial Reports',
  '/audit-logs': 'Audit Logs & Compliance',
  '/settings': 'System Settings',
};

function getPageTitle(pathname) {
  if (ROUTE_TITLES[pathname]) {
    return ROUTE_TITLES[pathname];
  }
  // Check prefix matches (e.g. /invoices/123 -> Invoices)
  if (pathname.startsWith('/invoices/review')) return 'Invoice Review';
  if (pathname.startsWith('/invoices/')) return 'Invoice Details';
  if (pathname.startsWith('/purchase-orders/')) return 'Purchase Order Details';
  if (pathname.startsWith('/vendors/')) return 'Vendor Details';

  return 'InvoiceAI Pro';
}

export default function AppLayout({ title: customTitle, children }) {
  const { user, logout } = useAuth();
  const location = useLocation();
  const [sidebarOpen, setSidebarOpen] = useState(false);

  // Auto-close sidebar on route change on mobile
  useEffect(() => {
    setSidebarOpen(false);
  }, [location.pathname]);

  const activeTitle = customTitle || getPageTitle(location.pathname);

  return (
    <div className="app-layout">
      {/* Sidebar Navigation */}
      <Sidebar
        isOpen={sidebarOpen}
        onToggle={setSidebarOpen}
        user={user}
        onLogout={logout}
      />

      {/* Main Content Area */}
      <div className="app-main-wrapper">
        <Header
          title={activeTitle}
          onToggleSidebar={() => setSidebarOpen((prev) => !prev)}
          user={user}
        />

        <main className="app-content-body">
          {children || <Outlet />}
        </main>
      </div>
    </div>
  );
}
