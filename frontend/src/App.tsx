import { BrowserRouter, Routes, Route, Navigate } from 'react-router';
import { AuthProvider } from './context/AuthContext';
import { ProtectedRoute } from './components/ProtectedRoute';
import { Layout } from './components/Layout';
import { ErrorBoundary } from './components/ErrorBoundary';
import { Login } from './pages/Login';
import { Documents } from './pages/Documents';
import { Chat } from './pages/Chat';
import { AdminUsers } from './pages/AdminUsers';
import { AuditTrail } from './pages/AuditTrail';
import { useAuth } from './context/AuthContext';

function HomeRoute() {
  const { user } = useAuth();
  const canUseChat = user?.role === 'user' || user?.role === 'hr_manager';

  if (canUseChat) return <Navigate to="/chat/new" replace />;

  return (
    <Navigate
      to={user?.role === 'admin' ? '/admin/users' : '/documents'}
      replace
    />
  );
}

export default function App() {
  return (
    <ErrorBoundary>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<Login />} />

            {/* Authenticated Routes with Shared Layout */}
            <Route
              element={
                <ProtectedRoute>
                  <Layout />
                </ProtectedRoute>
              }
            >
              <Route path="/" element={<HomeRoute />} />
              <Route
                path="/chat/:conversationId"
                element={
                  <ProtectedRoute allowedRoles={['user', 'hr_manager']}>
                    <Chat />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/documents"
                element={
                  <div className="p-8">
                    <Documents />
                  </div>
                }
              />
              <Route
                path="/admin/users"
                element={
                  <ProtectedRoute requireAdmin={true}>
                    <div className="p-8">
                      <AdminUsers />
                    </div>
                  </ProtectedRoute>
                }
              />
              <Route
                path="/admin/audit"
                element={
                  <ProtectedRoute requireAdmin={true}>
                    <div className="p-8">
                      <AuditTrail />
                    </div>
                  </ProtectedRoute>
                }
              />
            </Route>

            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </ErrorBoundary>
  );
}
