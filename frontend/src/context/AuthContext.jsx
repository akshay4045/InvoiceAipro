import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
import { authApi } from '../api/endpoints';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => localStorage.getItem('invoiceai_token') || null);
  const [user, setUser] = useState(() => {
    const saved = localStorage.getItem('invoiceai_user');
    try {
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });
  const [company, setCompany] = useState(() => {
    const saved = localStorage.getItem('invoiceai_company');
    try {
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });
  const [isLoading, setIsLoading] = useState(true);

  // Logout handler
  const logout = useCallback(async () => {
    try {
      if (token) {
        await authApi.logout().catch(() => {});
      }
    } finally {
      localStorage.removeItem('invoiceai_token');
      localStorage.removeItem('invoiceai_user');
      localStorage.removeItem('invoiceai_company');
      setToken(null);
      setUser(null);
      setCompany(null);
    }
  }, [token]);

  // Handle unauthorized events dispatched by apiClient
  useEffect(() => {
    const handleUnauthorized = () => {
      logout();
    };
    window.addEventListener('auth:unauthorized', handleUnauthorized);
    return () => window.removeEventListener('auth:unauthorized', handleUnauthorized);
  }, [logout]);

  // Initial authentication verification on app load
  useEffect(() => {
    async function verifyAuth() {
      if (!token) {
        setIsLoading(false);
        return;
      }
      try {
        const userData = await authApi.getMe();
        setUser(userData);
        localStorage.setItem('invoiceai_user', JSON.stringify(userData));
      } catch (err) {
        console.error('Failed to restore authentication session:', err);
        logout();
      } finally {
        setIsLoading(false);
      }
    }

    verifyAuth();
  }, [token, logout]);

  // Login action
  const login = async (credentials) => {
    setIsLoading(true);
    try {
      const response = await authApi.login(credentials);
      const { access_token, user: userData } = response;

      localStorage.setItem('invoiceai_token', access_token);
      localStorage.setItem('invoiceai_user', JSON.stringify(userData));

      setToken(access_token);
      setUser(userData);

      return response;
    } finally {
      setIsLoading(false);
    }
  };

  // Register action
  const register = async (registrationData) => {
    setIsLoading(true);
    try {
      const response = await authApi.register(registrationData);
      const { access_token, user: userData } = response;

      localStorage.setItem('invoiceai_token', access_token);
      localStorage.setItem('invoiceai_user', JSON.stringify(userData));

      setToken(access_token);
      setUser(userData);

      return response;
    } finally {
      setIsLoading(false);
    }
  };

  const updateUser = (updatedUser) => {
    setUser(updatedUser);
    localStorage.setItem('invoiceai_user', JSON.stringify(updatedUser));
  };

  const value = {
    token,
    user,
    company,
    isAuthenticated: Boolean(token && user),
    isLoading,
    login,
    register,
    logout,
    updateUser,
    setCompany,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}

export default AuthContext;
