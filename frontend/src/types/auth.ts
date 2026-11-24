export type UserRole = 'admin' | 'user' | 'hr_manager' | 'finance_manager' | 'employee' | 'guest';

export interface User {
    id: string;
    email: string;
    role: UserRole;
}

export interface LoginResponse {
    access_token: string;
    refresh_token: string;
    token_type: string;
}

export interface JwtPayload {
    sub: string;
    email: string;
    role: UserRole;
    exp: number;
}
