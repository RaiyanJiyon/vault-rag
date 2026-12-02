import React, { useCallback, useEffect, useState } from 'react';
import {
  Users,
  UserPlus,
  CheckCircle2,
  XCircle,
  RefreshCw,
  AlertCircle,
  X,
} from 'lucide-react';
import { fetchUsers, createUser, updateUser } from '../services/admin';
import type { AdminUserRecord, UserRole } from '../types/admin';
import { useAuth } from '../context/AuthContext';

export function AdminUsers() {
  const { user: currentUser } = useAuth();
  const [users, setUsers] = useState<AdminUserRecord[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [mutatingUserId, setMutatingUserId] = useState<string | null>(null);

  // Modal State
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [role, setRole] = useState<UserRole>('user');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const closeModal = useCallback(() => {
    setIsModalOpen(false);
    setEmail('');
    setPassword('');
    setRole('user');
    setFormError(null);
  }, []);

  useEffect(() => {
    if (!isModalOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !isSubmitting) {
        closeModal();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [isModalOpen, isSubmitting, closeModal]);

  const loadUsers = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const data = await fetchUsers();
      setUsers(data.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load users');
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    fetchUsers(1, 50, controller.signal)
      .then((data) => {
        setUsers(data.items);
        setError(null);
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') return;
        setError(err instanceof Error ? err.message : 'Failed to load users');
      })
      .finally(() => {
        setIsLoading(false);
      });
    return () => {
      controller.abort();
    };
  }, []);

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!email.trim() || !password) return;
    setIsSubmitting(true);
    setFormError(null);

    try {
      await createUser({ email: email.trim(), password, role });
      closeModal();
      await loadUsers();
    } catch (err) {
      setFormError(
        err instanceof Error ? err.message : 'Failed to create user'
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleToggleStatus = async (targetUser: AdminUserRecord) => {
    if (targetUser.id === currentUser?.id) {
      setError('You cannot deactivate your own administrative account.');
      return;
    }
    setMutatingUserId(targetUser.id);
    setError(null);
    try {
      await updateUser(targetUser.id, { is_active: !targetUser.is_active });
      await loadUsers();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update user');
    } finally {
      setMutatingUserId(null);
    }
  };

  const handleRoleChange = async (
    targetUser: AdminUserRecord,
    newRole: UserRole
  ) => {
    setMutatingUserId(targetUser.id);
    setError(null);
    try {
      await updateUser(targetUser.id, { role: newRole });
      await loadUsers();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Failed to update user role'
      );
    } finally {
      setMutatingUserId(null);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 border-b border-slate-800/80 pb-5 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="flex items-center gap-2.5 text-2xl font-bold tracking-tight text-white">
            <Users className="h-6 w-6 text-emerald-400" /> User Management
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Manage authorized users, assign role-based access permissions, and
            monitor active statuses.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => void loadUsers()}
            disabled={isLoading}
            className="flex items-center gap-2 rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-sm font-medium text-slate-300 transition hover:bg-slate-800"
          >
            <RefreshCw
              className={`h-4 w-4 ${isLoading ? 'animate-spin' : ''}`}
            />
            Refresh
          </button>
          <button
            type="button"
            onClick={() => setIsModalOpen(true)}
            className="flex items-center gap-2 rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white shadow-lg shadow-emerald-950/40 transition hover:bg-emerald-500"
          >
            <UserPlus className="h-4 w-4" /> Add User
          </button>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-center gap-3 rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-400"
        >
          <AlertCircle className="h-5 w-5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Users Table */}
      <div className="overflow-hidden rounded-xl border border-slate-800/80 bg-slate-900/60 backdrop-blur-sm">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm text-slate-300">
            <thead className="border-b border-slate-800 bg-slate-950/60 text-xs uppercase tracking-wider text-slate-400">
              <tr>
                <th className="px-6 py-4">User</th>
                <th className="px-6 py-4">Role</th>
                <th className="px-6 py-4">Status</th>
                <th className="px-6 py-4">Last Login</th>
                <th className="px-6 py-4">Created Date</th>
                <th className="px-6 py-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-medium">
              {isLoading && users.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-12 text-center text-slate-500">
                    <RefreshCw className="mx-auto mb-2 h-6 w-6 animate-spin text-emerald-500" />
                    Loading user directory...
                  </td>
                </tr>
              ) : users.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-12 text-center text-slate-500">
                    No users found.
                  </td>
                </tr>
              ) : (
                users.map((u) => {
                  const isSelf = u.id === currentUser?.id;
                  const isRowBusy = mutatingUserId === u.id;
                  return (
                    <tr key={u.id} className="transition hover:bg-slate-800/30">
                      <td className="px-6 py-4">
                        <div className="font-semibold text-slate-100">
                          {u.email}
                        </div>
                        <div className="font-mono text-xs text-slate-500">
                          {u.id}
                        </div>
                      </td>
                      <td className="px-6 py-4">
                        <select
                          aria-label={`Role for ${u.email}`}
                          value={u.role}
                          onChange={(e) =>
                            void handleRoleChange(u, e.target.value as UserRole)
                          }
                          disabled={isSelf || isRowBusy}
                          className="rounded-lg border border-slate-800 bg-slate-950 px-2.5 py-1 text-xs text-slate-200 focus:outline-none focus:ring-1 focus:ring-emerald-500 disabled:opacity-50"
                        >
                          <option value="admin">Admin</option>
                          <option value="hr_manager">HR Manager</option>
                          <option value="user">Standard User</option>
                        </select>
                      </td>
                      <td className="px-6 py-4">
                        {u.is_active ? (
                          <span className="inline-flex items-center gap-1.5 text-xs text-emerald-400">
                            <CheckCircle2 className="h-3.5 w-3.5" /> Active
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1.5 text-xs text-slate-500">
                            <XCircle className="h-3.5 w-3.5" /> Inactive
                          </span>
                        )}
                      </td>
                      <td className="px-6 py-4 text-xs text-slate-400">
                        {u.last_login_at
                          ? new Date(u.last_login_at).toLocaleString()
                          : 'Never'}
                      </td>
                      <td className="px-6 py-4 text-xs text-slate-400">
                        {new Date(u.created_at).toLocaleDateString()}
                      </td>
                      <td className="px-6 py-4 text-right">
                        {!isSelf && (
                          <button
                            type="button"
                            disabled={isRowBusy}
                            onClick={() => void handleToggleStatus(u)}
                            className={`rounded border px-2.5 py-1 text-xs transition disabled:opacity-50 ${
                              u.is_active
                                ? 'border-rose-900/60 text-rose-400 hover:bg-rose-950/40'
                                : 'border-emerald-900/60 text-emerald-400 hover:bg-emerald-950/40'
                            }`}
                          >
                            {u.is_active ? 'Deactivate' : 'Activate'}
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Add User Modal */}
      {isModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm">
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="create-user-modal-title"
            className="w-full max-w-md space-y-5 rounded-xl border border-slate-800 bg-slate-900 p-6 shadow-2xl"
          >
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h2
                id="create-user-modal-title"
                className="flex items-center gap-2 text-lg font-bold text-white"
              >
                <UserPlus className="h-5 w-5 text-emerald-400" /> Create New
                User
              </h2>
              <button
                type="button"
                aria-label="Close create user dialog"
                onClick={closeModal}
                className="text-slate-400 hover:text-white"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            {formError && (
              <div
                role="alert"
                className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-400"
              >
                {formError}
              </div>
            )}

            <form onSubmit={handleCreateUser} className="space-y-4">
              <div>
                <label
                  htmlFor="new-user-email"
                  className="mb-1 block text-xs font-medium text-slate-300"
                >
                  Email Address
                </label>
                <input
                  id="new-user-email"
                  type="email"
                  required
                  autoComplete="off"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@company.com"
                  className="w-full rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-white focus:outline-none focus:ring-1 focus:ring-emerald-500"
                />
              </div>

              <div>
                <label
                  htmlFor="new-user-password"
                  className="mb-1 block text-xs font-medium text-slate-300"
                >
                  Temporary Password (min 8 chars)
                </label>
                <input
                  id="new-user-password"
                  type="password"
                  required
                  minLength={8}
                  autoComplete="new-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-white focus:outline-none focus:ring-1 focus:ring-emerald-500"
                />
              </div>

              <div>
                <label
                  htmlFor="new-user-role"
                  className="mb-1 block text-xs font-medium text-slate-300"
                >
                  System Role
                </label>
                <select
                  id="new-user-role"
                  value={role}
                  onChange={(e) => setRole(e.target.value as UserRole)}
                  className="w-full rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-white focus:outline-none focus:ring-1 focus:ring-emerald-500"
                >
                  <option value="user">Standard User (Ask questions)</option>
                  <option value="hr_manager">
                    HR Manager (Ask &amp; view HR/department policies)
                  </option>
                  <option value="admin">
                    Administrator (Upload documents, view audit trail)
                  </option>
                </select>
              </div>

              <div className="flex justify-end gap-3 border-t border-slate-800 pt-3">
                <button
                  type="button"
                  onClick={closeModal}
                  className="px-4 py-2 text-xs font-medium text-slate-400 hover:text-white"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isSubmitting}
                  className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-medium text-white transition hover:bg-emerald-500 disabled:opacity-50"
                >
                  {isSubmitting ? 'Creating...' : 'Create Account'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
