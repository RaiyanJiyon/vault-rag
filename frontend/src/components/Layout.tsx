import type { ReactNode } from 'react';
import { Link, Outlet, useLocation } from 'react-router';
import {
  Shield,
  MessageSquare,
  FileText,
  Users,
  ShieldCheck,
  LogOut,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

export function Layout({ children }: { children?: ReactNode }) {
  const { user, isAdmin, logout } = useAuth();
  const location = useLocation();

  const navigation = [
    { name: 'AI Chat', href: '/', icon: MessageSquare },
    { name: 'Documents', href: '/documents', icon: FileText },
    ...(isAdmin
      ? [
          { name: 'User Management', href: '/admin/users', icon: Users },
          { name: 'Audit Trail', href: '/admin/audit', icon: ShieldCheck },
        ]
      : []),
  ];

  return (
    <div className="flex h-screen bg-slate-950 text-slate-100">
      {/* Sidebar */}
      <aside className="flex w-64 shrink-0 flex-col border-r border-slate-800/80 bg-slate-900/50">
        {/* Logo */}
        <div className="flex h-16 items-center gap-3 border-b border-slate-800 px-6">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-emerald-500/10 ring-1 ring-emerald-500/20">
            <Shield className="h-5 w-5 text-emerald-400" />
          </div>
          <div>
            <h1 className="text-base font-bold leading-none text-white">
              VaultRAG
            </h1>
            <span className="text-[10px] font-medium uppercase tracking-wider text-emerald-400/80">
              Enterprise v0.1
            </span>
          </div>
        </div>

        {/* Navigation Links */}
        <nav
          aria-label="Main navigation"
          className="flex-1 space-y-1 px-3 py-4"
        >
          {navigation.map((item) => {
            const isActive = location.pathname === item.href;
            const Icon = item.icon;
            return (
              <Link
                key={item.name}
                to={item.href}
                aria-current={isActive ? 'page' : undefined}
                className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                  isActive
                    ? 'bg-emerald-500/10 text-emerald-400 ring-1 ring-emerald-500/20'
                    : 'text-slate-400 hover:bg-slate-800/60 hover:text-slate-200'
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.name}</span>
              </Link>
            );
          })}
        </nav>

        {/* User Card & Logout */}
        <div className="border-t border-slate-800 p-4">
          <div className="flex items-center justify-between gap-2">
            <div className="truncate">
              <p className="truncate text-xs font-medium text-slate-200">
                {user?.email}
              </p>
              <span className="inline-block rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-emerald-400">
                {user?.role}
              </span>
            </div>
            <button
              type="button"
              onClick={() => void logout()}
              title="Sign Out"
              aria-label="Sign out"
              className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-slate-200"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </div>
      </aside>

      {/* Main Content Viewport */}
      <main className="flex-1 overflow-auto bg-slate-950">
        {children ?? <Outlet />}
      </main>
    </div>
  );
}
