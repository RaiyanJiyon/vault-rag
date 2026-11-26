import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { Login } from '../Login';
import * as AuthContextModule from '../../context/AuthContext';

vi.mock('../../context/AuthContext', () => ({
  useAuth: vi.fn(),
}));

const mockedUseAuth = vi.mocked(AuthContextModule.useAuth);

describe('Login Page', () => {
  const mockLogin = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    mockedUseAuth.mockReturnValue({
      user: null,
      token: null,
      isAuthenticated: false,
      isAdmin: false,
      isLoading: false,
      login: mockLogin,
      logout: vi.fn(),
    });
  });

  it('submits email and password when form is submitted', async () => {
    const user = userEvent.setup();
    mockLogin.mockResolvedValueOnce(undefined);

    render(
      <MemoryRouter>
        <Login />
      </MemoryRouter>
    );

    await user.type(
      screen.getByPlaceholderText('admin@vaultrag.io'),
      'admin@vaultrag.io'
    );
    await user.type(
      screen.getByPlaceholderText('••••••••••••'),
      'SecretPass123!'
    );
    await user.click(screen.getByRole('button', { name: /Sign in/i }));

    expect(mockLogin).toHaveBeenCalledWith(
      'admin@vaultrag.io',
      'SecretPass123!'
    );
  });

  it('displays error message when login fails', async () => {
    const user = userEvent.setup();
    mockLogin.mockRejectedValueOnce(new Error('Invalid email or password'));

    render(
      <MemoryRouter>
        <Login />
      </MemoryRouter>
    );

    await user.type(
      screen.getByPlaceholderText('admin@vaultrag.io'),
      'wrong@vaultrag.io'
    );
    await user.type(screen.getByPlaceholderText('••••••••••••'), 'wrongpass');
    await user.click(screen.getByRole('button', { name: /Sign in/i }));

    expect(
      await screen.findByText('Invalid email or password')
    ).toBeInTheDocument();
  });
});
