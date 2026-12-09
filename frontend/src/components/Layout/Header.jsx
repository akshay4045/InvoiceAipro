import React, { useState } from 'react';
import { Menu, Bell, Check, ExternalLink } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import './Header.css';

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

export default function Header({ title = 'Dashboard', onToggleSidebar, user: propUser }) {
  const auth = useAuth?.() || {};
  const user = propUser || auth.user;
  const navigate = useNavigate();

  const [showNotifications, setShowNotifications] = useState(false);
  const [unreadCount, setUnreadCount] = useState(3);
  const [notifications, setNotifications] = useState([
    {
      id: 1,
      title: 'Invoice #INV-2026-089 flagged for risk',
      time: '10m ago',
      unread: true,
      link: '/invoices/review',
    },
    {
      id: 2,
      title: 'PO Matching completed for PO-4821',
      time: '1h ago',
      unread: true,
      link: '/po-matching',
    },
    {
      id: 3,
      title: 'Vendor Acro Corp updated bank credentials',
      time: '3h ago',
      unread: true,
      link: '/vendors',
    },
  ]);

  const initials = getInitials(user);
  const displayName = user?.full_name || user?.name || user?.email || 'User';

  const handleMarkAllRead = () => {
    setNotifications((prev) => prev.map((n) => ({ ...n, unread: false })));
    setUnreadCount(0);
  };

  const handleNotificationClick = (item) => {
    if (item.unread) {
      setNotifications((prev) =>
        prev.map((n) => (n.id === item.id ? { ...n, unread: false } : n))
      );
      setUnreadCount((c) => Math.max(0, c - 1));
    }
    setShowNotifications(false);
    if (item.link) {
      navigate(item.link);
    }
  };

  return (
    <header className="app-header">
      <div className="app-header-left">
        {onToggleSidebar && (
          <button
            type="button"
            className="header-mobile-toggle"
            onClick={onToggleSidebar}
            aria-label="Toggle navigation menu"
          >
            <Menu size={20} />
          </button>
        )}
        <h1 className="header-page-title">{title}</h1>
      </div>

      <div className="app-header-right">
        {/* Notification bell and dropdown */}
        <div className="header-notification-wrapper">
          <button
            type="button"
            className="header-icon-btn"
            onClick={() => setShowNotifications((prev) => !prev)}
            aria-label="Notifications"
            title="Notifications"
          >
            <Bell size={19} />
            {unreadCount > 0 && (
              <span className="header-badge-dot" aria-label={`${unreadCount} unread notifications`} />
            )}
          </button>

          {showNotifications && (
            <>
              <div
                className="header-dropdown-backdrop"
                onClick={() => setShowNotifications(false)}
              />
              <div className="header-notification-dropdown">
                <div className="header-dropdown-header">
                  <span className="header-dropdown-title">Notifications</span>
                  {unreadCount > 0 && (
                    <button
                      type="button"
                      className="header-dropdown-action"
                      onClick={handleMarkAllRead}
                    >
                      <Check size={14} />
                      <span>Mark all read</span>
                    </button>
                  )}
                </div>

                <div className="header-notification-list">
                  {notifications.length === 0 ? (
                    <div className="header-empty-notifications">
                      No notifications right now
                    </div>
                  ) : (
                    notifications.map((item) => (
                      <div
                        key={item.id}
                        className={`header-notification-item ${item.unread ? 'unread' : ''}`}
                        onClick={() => handleNotificationClick(item)}
                      >
                        <div className="header-notification-content">
                          <p className="header-notification-text">{item.title}</p>
                          <span className="header-notification-time">{item.time}</span>
                        </div>
                        <ExternalLink size={14} className="header-notification-link-icon" />
                      </div>
                    ))
                  )}
                </div>
              </div>
            </>
          )}
        </div>

        {/* User profile avatar */}
        <div
          className="header-user-avatar-btn"
          onClick={() => navigate('/settings')}
          title={`${displayName} - Go to Settings`}
          role="button"
          tabIndex={0}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ' ') {
              navigate('/settings');
            }
          }}
        >
          <div className="header-user-avatar">{initials}</div>
        </div>
      </div>
    </header>
  );
}
