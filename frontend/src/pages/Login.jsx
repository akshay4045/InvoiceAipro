import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { FileText, Mail, Lock, Eye, EyeOff, ArrowRight, AlertCircle, ShieldCheck } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import LoadingSpinner from '../components/common/LoadingSpinner';
import './Login.css';

export default function Login() {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const { login } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');

    const cleanEmail = email.trim();
    if (!cleanEmail) {
      setError('Please enter your email address.');
      return;
    }
    if (!password) {
      setError('Please enter your password.');
      return;
    }

    setIsSubmitting(true);
    try {
      await login({
        email: cleanEmail,
        password: password,
      });
      toast.success('Welcome back to InvoiceAI Pro!', 'Login Successful');
      navigate('/dashboard');
    } catch (err) {
      const msg = err.data?.detail || err.message || 'Invalid email or password.';
      setError(msg);
      toast.error(msg, 'Authentication Failed');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="login-container">
      <div className="login-card">
        {/* Brand Header */}
        <div className="login-header">
          <div className="login-logo-wrapper">
            <div className="login-logo-icon">
              <FileText size={28} />
            </div>
            <div className="login-brand-text">
              <span className="brand-title">InvoiceAI</span>
              <span className="brand-badge">PRO</span>
            </div>
          </div>
          <h1 className="login-headline">Sign in to your account</h1>
          <p className="login-subtext">Enterprise Document Intelligence & Vendor Risk Analytics</p>
        </div>

        {/* Error Alert */}
        {error && (
          <div className="login-alert error">
            <AlertCircle size={18} className="alert-icon" />
            <div className="alert-text">{error}</div>
          </div>
        )}

        {/* Login Form */}
        <form onSubmit={handleSubmit} className="login-form" noValidate>
          <div className="form-group">
            <label htmlFor="email" className="form-label">
              Work Email Address
            </label>
            <div className="input-icon-wrapper">
            
              <input
                id="email"
                type="email"
                autoComplete="email"
                required
                placeholder="name@company.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="form-input"
                disabled={isSubmitting}
              />
            </div>
          </div>

          <div className="form-group">
            <div className="label-with-link">
              <label htmlFor="password" className="form-label">
                Password
              </label>
            </div>
            <div className="input-icon-wrapper">
             
              <input
                id="password"
                type={showPassword ? 'text' : 'password'}
                autoComplete="current-password"
                required
                placeholder="••••••••"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="form-input"
                disabled={isSubmitting}
              />
              <button
                type="button"
                className="password-toggle-btn"
                onClick={() => setShowPassword(!showPassword)}
                tabIndex={-1}
                aria-label={showPassword ? 'Hide password' : 'Show password'}
              >
                {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
              </button>
            </div>
          </div>

          <button
            type="submit"
            className="login-submit-btn"
            disabled={isSubmitting}
          >
            {isSubmitting ? (
              <span className="btn-loading-content">
                <LoadingSpinner size="sm" color="white" />
                <span>Signing in...</span>
              </span>
            ) : (
              <span className="btn-content">
                <span>Sign In</span>
                <ArrowRight size={18} />
              </span>
            )}
          </button>
        </form>

        {/* Footer Links */}
        <div className="login-footer">
          <p className="register-prompt">
            Don't have an enterprise account?{' '}
            <Link to="/register" className="register-link">
              Register organization
            </Link>
          </p>
          <div className="login-security-notice">
            <ShieldCheck size={14} className="security-icon" />
            <span>256-Bit SSL Encrypted • SOC2 Compliant Multi-Tenant Isolation</span>
          </div>
        </div>
      </div>
    </div>
  );
}
