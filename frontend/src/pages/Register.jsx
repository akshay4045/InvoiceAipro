import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  FileText,
  Mail,
  Lock,
  Eye,
  EyeOff,
  Building,
  User,
  Hash,
  ArrowRight,
  AlertCircle,
  ShieldCheck,
  CheckCircle2,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import LoadingSpinner from '../components/common/LoadingSpinner';
import './Register.css';

export default function Register() {
  const [formData, setFormData] = useState({
    company_name: '',
    tax_id: '',
    full_name: '',
    email: '',
    password: '',
    confirm_password: '',
  });

  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [error, setError] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const { register } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();

  const handleChange = (e) => {
    const { name, value } = e.target;
    setFormData((prev) => ({ ...prev, [name]: value }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');

    if (!formData.company_name.trim()) {
      setError('Company name is required.');
      return;
    }
    if (!formData.full_name.trim()) {
      setError('Administrator full name is required.');
      return;
    }
    if (!formData.email.trim()) {
      setError('Work email is required.');
      return;
    }
    if (!formData.password) {
      setError('Password is required.');
      return;
    }
    if (formData.password.length < 8) {
      setError('Password must be at least 8 characters long.');
      return;
    }
    if (formData.password !== formData.confirm_password) {
      setError('Passwords do not match.');
      return;
    }

    setIsSubmitting(true);
    try {
      await register({
        company_name: formData.company_name.trim(),
        tax_id: formData.tax_id.trim() || undefined,
        full_name: formData.full_name.trim(),
        email: formData.email.trim().toLowerCase(),
        password: formData.password,
      });

      toast.success('Your company tenant has been registered successfully!', 'Welcome to InvoiceAI Pro');
      navigate('/dashboard');
    } catch (err) {
      const msg = err.data?.detail || err.message || 'Registration failed. Please verify your details.';
      setError(msg);
      toast.error(msg, 'Registration Error');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="register-container">
      <div className="register-card">
        {/* Brand Header */}
        <div className="register-header">
          <div className="register-logo-wrapper">
            <div className="register-logo-icon">
              <FileText size={28} />
            </div>
            <div className="register-brand-text">
              <span className="brand-title">InvoiceAI</span>
              <span className="brand-badge">PRO</span>
            </div>
          </div>
          <h1 className="register-headline">Register Organization</h1>
          <p className="register-subtext">Set up your secure, isolated tenant workspace</p>
        </div>

        {/* Error Alert */}
        {error && (
          <div className="register-alert error">
            <AlertCircle size={18} className="alert-icon" />
            <div className="alert-text">{error}</div>
          </div>
        )}

        <form onSubmit={handleSubmit} className="register-form" noValidate>
          {/* Section: Organization Details */}
          <div className="form-section-title">
            
            <span>Organization Details</span>
          </div>

          <div className="form-row">
            <div className="form-group flex-2">
              <label htmlFor="company_name" className="form-label">
                Company Name *
              </label>
              <div className="input-icon-wrapper">
                <Building size={18} className="input-icon" />
               <input
                  id="company_name"
                    name="company_name"
                    type="text"
                    required
                    placeholder="Acme Global Inc."
                    value={formData.company_name}
                    onChange={handleChange}
                  />
              </div>
            </div>

            <div className="form-group flex-1">
              <label htmlFor="tax_id" className="form-label">
                Tax ID / EIN <span className="optional">(optional)</span>
              </label>
              <div className="input-icon-wrapper">
                <Hash size={18} className="input-icon" />
                <input
                  id="tax_id"
                  name="tax_id"
                  type="text"
                  placeholder="XX-XXXXXXX"
                  value={formData.tax_id}
                  onChange={handleChange}
                  className="form-input"
                  disabled={isSubmitting}
                />
              </div>
            </div>
          </div>

          {/* Section: Admin User */}
          <div className="form-section-title">
            
            <span>Administrator Account</span>
          </div>

          <div className="form-group">
            <label htmlFor="full_name" className="form-label">
              Full Name *
            </label>
            <div className="input-icon-wrapper">
              
              <input
    id="full_name"
    name="full_name"
    type="text"
    required
    placeholder="Jane Doe"
    value={formData.full_name}
    onChange={handleChange}
/>
            </div>
          </div>

          <div className="form-group">
            <label htmlFor="email" className="form-label">
              Work Email Address *
            </label>
            <div className="input-icon-wrapper">
               
              <input
    id="email"
    name="email"
    type="email"
    autoComplete="email"
    required
    placeholder="jane@acme.com"
    value={formData.email}
    onChange={handleChange}
    className="form-input"
    disabled={isSubmitting}
/>
            </div>
          </div>

          <div className="form-row">
            <div className="form-group flex-1">
              <label htmlFor="password" className="form-label">
                Password (min 8 chars) *
              </label>
              <div className="input-icon-wrapper">
                <Lock size={18} className="input-icon" />
                <input
                  id="password"
                  name="password"
                  type={showPassword ? 'text' : 'password'}
                  required
                  placeholder="••••••••"
                  value={formData.password}
                  onChange={handleChange}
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

            <div className="form-group flex-1">
              <label htmlFor="confirm_password" className="form-label">
                Confirm Password *
              </label>
              <div className="input-icon-wrapper">
                <Lock size={18} className="input-icon" />
                <input
                  id="confirm_password"
                  name="confirm_password"
                  type={showConfirmPassword ? 'text' : 'password'}
                  required
                  placeholder="••••••••"
                  value={formData.confirm_password}
                  onChange={handleChange}
                  className="form-input"
                  disabled={isSubmitting}
                />
                <button
                  type="button"
                  className="password-toggle-btn"
                  onClick={() => setShowConfirmPassword(!showConfirmPassword)}
                  tabIndex={-1}
                  aria-label={showConfirmPassword ? 'Hide password' : 'Show password'}
                >
                  {showConfirmPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>
            </div>
          </div>

          <button
            type="submit"
            className="register-submit-btn"
            disabled={isSubmitting}
          >
            {isSubmitting ? (
              <span className="btn-loading-content">
                <LoadingSpinner size="sm" color="white" />
                <span>Creating tenant workspace...</span>
              </span>
            ) : (
              <span className="btn-content">
                <span>Create Enterprise Account</span>
                <ArrowRight size={18} />
              </span>
            )}
          </button>
        </form>

        {/* Footer */}
        <div className="register-footer">
          <p className="login-prompt">
            Already have an organization workspace?{' '}
            <Link to="/login" className="login-link">
              Sign in
            </Link>
          </p>
          <div className="register-security-notice">
            <ShieldCheck size={14} className="security-icon" />
            <span>Multi-Tenant DB Encryption • Strict Tenant Isolation • Audit Logged</span>
          </div>
        </div>
      </div>
    </div>
  );
}
