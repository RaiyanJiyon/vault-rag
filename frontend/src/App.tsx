import { BrowserRouter, Routes, Route, Navigate } from 'react-router';
import { AuthProvider } from './context/AuthContext';
import { ProtectedRoute } from './components/ProtectedRoute';
import { Layout } from './components/Layout';
import { Login } from './pages/Login';

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<Login />} />

          {/* Protected Main Routes */}
          <Route
            path="/"
            element={
              <ProtectedRoute>
                <Layout>
                  <div className="p-8">
                    <h2 className="text-xl font-bold">AI Chat Dashboard</h2>
                    <p className="text-sm text-slate-400 mt-1">Ready for Sprint 5 Step 3.</p>
                  </div>
                </Layout>
              </ProtectedRoute>
            }
          />

          <Route
            path="/documents"
            element={
              <ProtectedRoute>
                <Layout>
                  <div className="p-8">
                    <h2 className="text-xl font-bold">Document Management</h2>
                    <p className="text-sm text-slate-400 mt-1">Ready for Sprint 5 Step 4.</p>
                  </div>
                </Layout>
              </ProtectedRoute>
            }
          />

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
