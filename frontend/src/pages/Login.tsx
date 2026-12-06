import React, { useState } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router';
import {
  AlertCircle,
  ArrowRight,
  Check,
  Eye,
  EyeOff,
  LockKeyhole,
  Mail,
  Shield,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { Alert, AlertDescription } from '../components/ui/alert';
import { Button } from '../components/ui/button';
import { Input } from '../components/ui/input';
import { Label } from '../components/ui/label';
import './Login.css';

export function Login() {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const { login, isAuthenticated } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from =
    (location.state as { from?: { pathname?: string } } | null)?.from
      ?.pathname || '/';

  if (isAuthenticated) {
    return <Navigate to={from} replace />;
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setIsSubmitting(true);

    try {
      await login(email, password);
      navigate(from, { replace: true });
    } catch (err: unknown) {
      if (err instanceof Error) {
        setError(err.message);
      } else {
        setError('Login failed. Please check your credentials.');
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <main className="login-page">
      <section className="login-card" aria-label="VaultRAG sign in">
        <div className="login-form-panel">
          <div className="login-brand" aria-label="VaultRAG">
            <span className="login-brand-mark">
              <Shield aria-hidden="true" />
            </span>
            <span>VaultRAG</span>
          </div>

          <div className="login-form-content">
            <header className="login-intro">
              <h1>Welcome back</h1>
              <p>Sign in to securely access your team’s knowledge workspace.</p>
            </header>

            {error && (
              <Alert variant="destructive" className="login-error">
                <AlertCircle aria-hidden="true" />
                <AlertDescription>{error}</AlertDescription>
              </Alert>
            )}

            <form onSubmit={handleSubmit} className="login-form">
              <div className="login-field">
                <Label htmlFor="login-email">Email</Label>
                <div className="login-input-wrap">
                  <Mail aria-hidden="true" />
                  <Input
                    id="login-email"
                    type="email"
                    required
                    autoComplete="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="admin@vaultrag.io"
                  />
                </div>
              </div>

              <div className="login-field">
                <Label htmlFor="login-password">Password</Label>
                <div className="login-input-wrap">
                  <LockKeyhole aria-hidden="true" />
                  <Input
                    id="login-password"
                    type={showPassword ? 'text' : 'password'}
                    required
                    autoComplete="current-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••••••"
                  />
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    className="login-password-toggle"
                    aria-label={
                      showPassword ? 'Hide password' : 'Show password'
                    }
                    aria-pressed={showPassword}
                    onClick={() => setShowPassword((visible) => !visible)}
                  >
                    {showPassword ? (
                      <EyeOff aria-hidden="true" />
                    ) : (
                      <Eye aria-hidden="true" />
                    )}
                  </Button>
                </div>
              </div>

              <Button
                type="submit"
                size="lg"
                variant="default"
                disabled={isSubmitting}
                className="login-submit"
              >
                {isSubmitting ? (
                  <span className="login-spinner" aria-label="Signing in" />
                ) : (
                  <>
                    <span>Sign in</span>
                    <ArrowRight aria-hidden="true" />
                  </>
                )}
              </Button>
            </form>

            <p className="login-footnote">
              <Shield aria-hidden="true" />
              Internal access only <span aria-hidden="true">·</span> All actions
              are audited
            </p>
          </div>
        </div>

        <aside className="login-story-panel">
          <div className="login-story-glow" aria-hidden="true" />
          <div className="login-story-copy">
            <p className="login-eyebrow">YOUR KNOWLEDGE, CONNECTED</p>
            <h2>Find answers in your trusted knowledge.</h2>
            <div className="login-quote-mark" aria-hidden="true">
              “
            </div>
            <blockquote>
              Bring your team’s documents together and get clear, cited
              answers—with sensitive information protected.
            </blockquote>
            <div className="login-story-caption">
              <span className="login-caption-icon">
                <Shield aria-hidden="true" />
              </span>
              <span>
                <strong>Built for secure teams</strong>
                <small>Private, permission-aware knowledge</small>
              </span>
            </div>
          </div>

          <div className="login-features">
            <div className="login-feature-heading">
              <span>MADE FOR YOUR WORKFLOW</span>
              <i />
            </div>
            <div className="login-feature-list">
              <span>
                <Check aria-hidden="true" /> Document search
              </span>
              <span>
                <Check aria-hidden="true" /> Cited responses
              </span>
              <span>
                <Check aria-hidden="true" /> Privacy controls
              </span>
            </div>
          </div>
        </aside>
      </section>
    </main>
  );
}
