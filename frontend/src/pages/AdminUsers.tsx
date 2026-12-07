import React, { useCallback, useEffect, useState } from 'react';
import {
  Users,
  UserPlus,
  CheckCircle2,
  XCircle,
  RefreshCw,
  AlertCircle,
  AlertTriangle,
  X,
} from 'lucide-react';
import { fetchUsers, createUser, updateUser } from '../services/admin';
import type { AdminUserRecord, UserRole } from '../types/admin';
import { useAuth } from '../context/AuthContext';
import { Alert, AlertDescription } from '../components/ui/alert';
import { Badge } from '../components/ui/badge';
import { Button } from '../components/ui/button';
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from '../components/ui/dialog';
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogMedia,
  AlertDialogTitle,
} from '../components/ui/alert-dialog';
import { Field, FieldLabel } from '../components/ui/field';
import { Input } from '../components/ui/input';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '../components/ui/select';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '../components/ui/table';

export function AdminUsers() {
  const { user: currentUser } = useAuth();
  const [users, setUsers] = useState<AdminUserRecord[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [mutatingUserId, setMutatingUserId] = useState<string | null>(null);
  const [userToDeactivate, setUserToDeactivate] =
    useState<AdminUserRecord | null>(null);
  const [deactivationError, setDeactivationError] = useState<string | null>(
    null
  );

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

  const handleToggleStatus = async (
    targetUser: AdminUserRecord,
    reportError: (message: string) => void = setError
  ) => {
    if (targetUser.id === currentUser?.id) {
      reportError('You cannot deactivate your own administrative account.');
      return false;
    }
    setMutatingUserId(targetUser.id);
    setError(null);
    try {
      await updateUser(targetUser.id, { is_active: !targetUser.is_active });
      await loadUsers();
      return true;
    } catch (err) {
      reportError(err instanceof Error ? err.message : 'Failed to update user');
      return false;
    } finally {
      setMutatingUserId(null);
    }
  };

  const handleConfirmDeactivation = async () => {
    if (!userToDeactivate) return;
    const didDeactivate = await handleToggleStatus(
      userToDeactivate,
      setDeactivationError
    );
    if (didDeactivate) setUserToDeactivate(null);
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
          <Button
            type="button"
            variant="outline"
            onClick={() => void loadUsers()}
            disabled={isLoading}
            className="flex items-center gap-2 rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-sm font-medium text-slate-300 transition hover:bg-slate-800"
          >
            <RefreshCw
              className={`h-4 w-4 ${isLoading ? 'animate-spin' : ''}`}
            />
            Refresh
          </Button>
          <Button
            type="button"
            variant="default"
            onClick={() => setIsModalOpen(true)}
            className="flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground shadow-lg shadow-primary/20 transition hover:bg-primary/90"
          >
            <UserPlus className="h-4 w-4" /> Add User
          </Button>
        </div>
      </div>

      {error && (
        <Alert variant="destructive" className="flex items-center gap-3 p-4">
          <AlertCircle className="h-5 w-5 shrink-0" />
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      {/* Users Table */}
      <div className="overflow-hidden rounded-xl border border-slate-800/80 bg-slate-900/60 backdrop-blur-sm">
        <Table className="text-left text-slate-300">
          <TableHeader className="bg-slate-950/60 text-xs uppercase tracking-wider text-slate-400">
            <TableRow>
              <TableHead className="px-6 py-4">User</TableHead>
              <TableHead className="px-6 py-4">Role</TableHead>
              <TableHead className="px-6 py-4">Status</TableHead>
              <TableHead className="px-6 py-4">Last Login</TableHead>
              <TableHead className="px-6 py-4">Created Date</TableHead>
              <TableHead className="px-6 py-4 text-right">Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody className="font-medium">
            {isLoading && users.length === 0 ? (
              <TableRow>
                <TableCell
                  colSpan={6}
                  className="py-12 text-center text-slate-500"
                >
                  <RefreshCw className="mx-auto mb-2 h-6 w-6 animate-spin text-emerald-500" />
                  Loading user directory...
                </TableCell>
              </TableRow>
            ) : users.length === 0 ? (
              <TableRow>
                <TableCell
                  colSpan={6}
                  className="py-12 text-center text-slate-500"
                >
                  No users found.
                </TableCell>
              </TableRow>
            ) : (
              users.map((u) => {
                const isSelf = u.id === currentUser?.id;
                const isRowBusy = mutatingUserId === u.id;
                return (
                  <TableRow key={u.id}>
                    <TableCell className="px-6 py-4">
                      <div className="font-semibold text-slate-100">
                        {u.email}
                      </div>
                      <div className="font-mono text-xs text-slate-500">
                        {u.id}
                      </div>
                    </TableCell>
                    <TableCell className="px-6 py-4">
                      <Select
                        value={u.role}
                        onValueChange={(value) => {
                          if (value) {
                            void handleRoleChange(u, value as UserRole);
                          }
                        }}
                        disabled={isSelf || isRowBusy}
                      >
                        <SelectTrigger
                          size="sm"
                          aria-label={`Role for ${u.email}`}
                        >
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem value="admin">Admin</SelectItem>
                          <SelectItem value="hr_manager">HR Manager</SelectItem>
                          <SelectItem value="user">Standard User</SelectItem>
                        </SelectContent>
                      </Select>
                    </TableCell>
                    <TableCell className="px-6 py-4">
                      {u.is_active ? (
                        <Badge variant="secondary" className="text-emerald-700">
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          Active
                        </Badge>
                      ) : (
                        <Badge variant="outline" className="text-slate-500">
                          <XCircle className="h-3.5 w-3.5" />
                          Inactive
                        </Badge>
                      )}
                    </TableCell>
                    <TableCell className="px-6 py-4 text-xs text-slate-400">
                      {u.last_login_at
                        ? new Date(u.last_login_at).toLocaleString()
                        : 'Never'}
                    </TableCell>
                    <TableCell className="px-6 py-4 text-xs text-slate-400">
                      {new Date(u.created_at).toLocaleDateString()}
                    </TableCell>
                    <TableCell className="px-6 py-4 text-right">
                      {!isSelf && (
                        <Button
                          type="button"
                          variant={u.is_active ? 'destructive' : 'outline'}
                          size="sm"
                          disabled={isRowBusy}
                          onClick={() => {
                            if (u.is_active) {
                              setError(null);
                              setDeactivationError(null);
                              setUserToDeactivate(u);
                            } else {
                              void handleToggleStatus(u);
                            }
                          }}
                        >
                          {u.is_active ? 'Deactivate' : 'Activate'}
                        </Button>
                      )}
                    </TableCell>
                  </TableRow>
                );
              })
            )}
          </TableBody>
        </Table>
      </div>

      {/* Add User Modal */}
      <Dialog
        open={isModalOpen}
        onOpenChange={(open) => {
          if (!open && !isSubmitting) closeModal();
        }}
      >
        <DialogContent
          className="max-w-md space-y-5 p-6"
          showCloseButton={false}
        >
          <DialogHeader className="flex-row items-center justify-between border-b border-border pb-3">
            <DialogTitle className="flex items-center gap-2 text-lg font-bold">
              <UserPlus className="h-5 w-5 text-primary" /> Create New User
            </DialogTitle>
            <DialogClose
              render={
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  aria-label="Close create user dialog"
                  onClick={closeModal}
                />
              }
            >
              <X className="h-5 w-5" />
            </DialogClose>
          </DialogHeader>

          {formError && (
            <Alert variant="destructive" className="text-xs">
              <AlertDescription>{formError}</AlertDescription>
            </Alert>
          )}

          <form onSubmit={handleCreateUser} className="space-y-4">
            <Field>
              <FieldLabel htmlFor="new-user-email" className="text-xs">
                Email Address
              </FieldLabel>
              <Input
                id="new-user-email"
                type="email"
                required
                autoComplete="off"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="name@company.com"
                className="h-10 bg-background text-sm"
              />
            </Field>

            <Field>
              <FieldLabel htmlFor="new-user-password" className="text-xs">
                Temporary Password (min 8 chars)
              </FieldLabel>
              <Input
                id="new-user-password"
                type="password"
                required
                minLength={8}
                autoComplete="new-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="h-10 bg-background text-sm"
              />
            </Field>

            <Field>
              <FieldLabel htmlFor="new-user-role" className="text-xs">
                System Role
              </FieldLabel>
              <Select
                value={role}
                onValueChange={(value) => {
                  if (value) setRole(value as UserRole);
                }}
              >
                <SelectTrigger
                  id="new-user-role"
                  className="h-10 w-full bg-background text-sm"
                >
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="user">
                    Standard User (Ask questions)
                  </SelectItem>
                  <SelectItem value="hr_manager">
                    HR Manager (Ask &amp; view HR/department policies)
                  </SelectItem>
                  <SelectItem value="admin">
                    Administrator (Upload documents, view audit trail)
                  </SelectItem>
                </SelectContent>
              </Select>
            </Field>

            <div className="flex justify-end gap-3 border-t border-border pt-3">
              <Button type="button" variant="ghost" onClick={closeModal}>
                Cancel
              </Button>
              <Button type="submit" disabled={isSubmitting}>
                {isSubmitting ? 'Creating...' : 'Create Account'}
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>

      <AlertDialog
        open={!!userToDeactivate}
        onOpenChange={(open) => {
          if (
            !open &&
            userToDeactivate &&
            mutatingUserId !== userToDeactivate.id
          ) {
            setUserToDeactivate(null);
            setDeactivationError(null);
          }
        }}
      >
        {userToDeactivate && (
          <AlertDialogContent size="sm">
            <AlertDialogHeader>
              <AlertDialogMedia className="bg-amber-500/10 text-amber-700">
                <AlertTriangle aria-hidden="true" />
              </AlertDialogMedia>
              <AlertDialogTitle>Deactivate this user?</AlertDialogTitle>
              <AlertDialogDescription>
                Deactivating <strong>{userToDeactivate.email}</strong> will
                immediately block their access. Their account and data will be
                retained, and you can reactivate them later.
              </AlertDialogDescription>
            </AlertDialogHeader>

            {deactivationError && (
              <Alert variant="destructive">
                <AlertCircle aria-hidden="true" />
                <AlertDescription>{deactivationError}</AlertDescription>
              </Alert>
            )}

            <AlertDialogFooter>
              <AlertDialogCancel
                disabled={mutatingUserId === userToDeactivate.id}
                onClick={() => {
                  setUserToDeactivate(null);
                  setDeactivationError(null);
                }}
              >
                Cancel
              </AlertDialogCancel>
              <Button
                type="button"
                variant="destructive"
                disabled={mutatingUserId === userToDeactivate.id}
                onClick={() => void handleConfirmDeactivation()}
              >
                {mutatingUserId === userToDeactivate.id
                  ? 'Deactivating...'
                  : 'Deactivate user'}
              </Button>
            </AlertDialogFooter>
          </AlertDialogContent>
        )}
      </AlertDialog>
    </div>
  );
}
