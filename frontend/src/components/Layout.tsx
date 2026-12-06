import { useState, type ReactNode } from 'react';
import { Link, Outlet, useLocation } from 'react-router';
import {
  Shield,
  MessageSquarePlus,
  FileText,
  Users,
  ShieldCheck,
  LogOut,
  PanelLeftClose,
  PanelLeftOpen,
  Menu,
  X,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import './Layout.css';

export function Layout({ children }: { children?: ReactNode }) {
  const { user, isAdmin, logout } = useAuth();
  const location = useLocation();
  const [isCollapsed, setIsCollapsed] = useState(false);
  const [isMobileOpen, setIsMobileOpen] = useState(false);
  const isChat = location.pathname === '/';

  const navigation = [
    { name: 'New chat', href: '/', icon: MessageSquarePlus },
    { name: 'Documents', href: '/documents', icon: FileText },
    ...(isAdmin
      ? [
          { name: 'User management', href: '/admin/users', icon: Users },
          { name: 'Audit trail', href: '/admin/audit', icon: ShieldCheck },
        ]
      : []),
  ];

  return (
    <div
      className={`workspace-shell ${isChat ? 'workspace-shell-chat' : 'workspace-shell-secondary'} ${isCollapsed ? 'sidebar-collapsed' : ''}`}
    >
      {isMobileOpen && (
        <button
          type="button"
          className="sidebar-scrim"
          aria-label="Close navigation"
          onClick={() => setIsMobileOpen(false)}
        />
      )}

      <aside
        className={`workspace-sidebar ${isMobileOpen ? 'mobile-open' : ''}`}
      >
        <div className="workspace-brand-row">
          <Link to="/" className="workspace-brand" aria-label="VaultRAG home">
            <span className="workspace-brand-icon">
              <Shield aria-hidden="true" />
            </span>
            <span className="workspace-brand-name">VaultRAG</span>
          </Link>
          <button
            type="button"
            className="sidebar-control desktop-sidebar-control"
            aria-label={isCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            title={isCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            onClick={() => setIsCollapsed((collapsed) => !collapsed)}
          >
            {isCollapsed ? <PanelLeftOpen /> : <PanelLeftClose />}
          </button>
          <button
            type="button"
            className="sidebar-control mobile-sidebar-control"
            aria-label="Close navigation"
            onClick={() => setIsMobileOpen(false)}
          >
            <X />
          </button>
        </div>

        <nav aria-label="Main navigation" className="workspace-nav">
          <p className="workspace-nav-label">WORKSPACE</p>
          {navigation.map((item) => {
            const isActive = location.pathname === item.href;
            const Icon = item.icon;
            return (
              <Link
                key={item.name}
                to={item.href}
                aria-current={isActive ? 'page' : undefined}
                title={isCollapsed ? item.name : undefined}
                onClick={() => setIsMobileOpen(false)}
                className={`workspace-nav-link ${isActive ? 'active' : ''}`}
              >
                <Icon aria-hidden="true" />
                <span>{item.name}</span>
              </Link>
            );
          })}
        </nav>

        <div className="workspace-sidebar-bottom">
          <div className="workspace-security-note">
            <ShieldCheck aria-hidden="true" />
            <span>
              <strong>Private workspace</strong>
              <small>Access is permission-aware</small>
            </span>
          </div>
          <div className="workspace-account">
            <div className="workspace-avatar" aria-hidden="true">
              {(user?.email?.[0] || 'U').toUpperCase()}
            </div>
            <div className="workspace-account-copy">
              <span className="workspace-account-email" title={user?.email}>
                {user?.email}
              </span>
              <span className="workspace-account-role">{user?.role}</span>
            </div>
            <button
              type="button"
              onClick={() => void logout()}
              title="Sign out"
              aria-label="Sign out"
              className="workspace-logout"
            >
              <LogOut aria-hidden="true" />
            </button>
          </div>
        </div>
      </aside>

      <main className="workspace-main">
        <div className="mobile-workspace-bar">
          <button
            type="button"
            className="sidebar-control"
            aria-label="Open navigation"
            onClick={() => setIsMobileOpen(true)}
          >
            <Menu />
          </button>
          <span>
            {isChat
              ? 'VaultRAG'
              : navigation.find((item) => item.href === location.pathname)
                  ?.name}
          </span>
        </div>
        {children ?? <Outlet />}
      </main>
    </div>
  );
}
