export type UserRole =
  'admin' | 'user' | 'hr_manager' | 'finance_manager' | 'employee' | 'guest';

export interface User {
  id: string;
  email: string;
  role: UserRole;
}

export interface LoginResponse {
  token_type: string;
  expires_in: number;
  user: User;
}
