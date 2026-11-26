import { describe, it, expect, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter, Routes, Route } from 'react-router';
import { ProtectedRoute } from '../ProtectedRoute';
import * as AuthContextModule from '../../context/AuthContext';

vi.mock('../../context/AuthContext', () => ({
  useAuth: vi.fn(),
}));

const mockedUseAuth = vi.mocked(AuthContextModule.useAuth);

describe('ProtectedRoute', () => {
  it('redirects unauthenticated users to /login', () => {
    mockedUseAuth.mockReturnValue({
      user: null,
      token: null,
      isAuthenticated: false,
      isAdmin: false,
      isLoading: false,
      login: vi.fn(),
      logout: vi.fn(),
    });

    render(
      <MemoryRouter initialEntries={['/documents']}>
        <Routes>
          <Route path="/login" element={<div>Login Page</div>} />
          <Route
            path="/documents"
            element={
              <ProtectedRoute>
                <div>Documents Page</div>
              </ProtectedRoute>
            }
          />
        </Routes>
      </MemoryRouter>
    );

    expect(screen.getByText('Login Page')).toBeInTheDocument();
    expect(screen.queryByText('Documents Page')).not.toBeInTheDocument();
  });

  it('redirects non-admin users away from admin routes', () => {
    mockedUseAuth.mockReturnValue({
      user: { id: 'u1', email: 'user@vaultrag.io', role: 'user' },
      token: 'mock-token',
      isAuthenticated: true,
      isAdmin: false,
      isLoading: false,
      login: vi.fn(),
      logout: vi.fn(),
    });

    render(
      <MemoryRouter initialEntries={['/admin/users']}>
        <Routes>
          <Route path="/" element={<div>Chat Home</div>} />
          <Route
            path="/admin/users"
            element={
              <ProtectedRoute requireAdmin={true}>
                <div>Admin Users</div>
              </ProtectedRoute>
            }
          />
        </Routes>
      </MemoryRouter>
    );

    expect(screen.getByText('Chat Home')).toBeInTheDocument();
    expect(screen.queryByText('Admin Users')).not.toBeInTheDocument();
  });

  it('renders protected content for authorized admins', () => {
    mockedUseAuth.mockReturnValue({
      user: { id: 'a1', email: 'admin@vaultrag.io', role: 'admin' },
      token: 'mock-token',
      isAuthenticated: true,
      isAdmin: true,
      isLoading: false,
      login: vi.fn(),
      logout: vi.fn(),
    });

    render(
      <MemoryRouter initialEntries={['/admin/users']}>
        <Routes>
          <Route
            path="/admin/users"
            element={
              <ProtectedRoute requireAdmin={true}>
                <div>Admin Users</div>
              </ProtectedRoute>
            }
          />
        </Routes>
      </MemoryRouter>
    );

    expect(screen.getByText('Admin Users')).toBeInTheDocument();
  });
});
