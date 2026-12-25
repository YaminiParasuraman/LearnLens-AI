import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
import {
  AUTH_EXPIRED_EVENT,
  loginUser,
  registerUser,
  fetchCurrentUser,
} from '../services/api';

const AuthContext = createContext(null);

const TOKEN_KEY = 'learnlens_token';

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  // On mount, check for existing token and restore session
  useEffect(() => {
    const token = localStorage.getItem(TOKEN_KEY);
    if (!token || token === 'undefined' || token === 'null') {
      localStorage.removeItem(TOKEN_KEY);
      setLoading(false);
      return;
    }

    // Proactively check if the JWT token is expired before sending any network request
    try {
      const parts = token.split('.');
      if (parts.length === 3) {
        const payload = JSON.parse(atob(parts[1].replace(/-/g, '+').replace(/_/g, '/')));
        if (payload.exp && Math.floor(Date.now() / 1000) >= payload.exp) {
          localStorage.removeItem(TOKEN_KEY);
          setUser(null);
          setLoading(false);
          return;
        }
      }
    } catch {
      localStorage.removeItem(TOKEN_KEY);
      setUser(null);
      setLoading(false);
      return;
    }

    fetchCurrentUser(token)
      .then((userData) => {
        if (userData) {
          setUser(userData);
        } else {
          localStorage.removeItem(TOKEN_KEY);
          setUser(null);
        }
      })
      .catch(() => {
        localStorage.removeItem(TOKEN_KEY);
        setUser(null);
      })
      .finally(() => setLoading(false));
  }, []);

  const login = useCallback(async (email, password) => {
    const data = await loginUser({ email, password });
    localStorage.setItem(TOKEN_KEY, data.access_token);
    setUser(data.user);
    return data;
  }, []);

  const register = useCallback(async (fullName, email, password) => {
    const data = await registerUser({ full_name: fullName, email, password });
    localStorage.setItem(TOKEN_KEY, data.access_token);
    setUser(data.user);
    return data;
  }, []);

  const logout = useCallback(() => {
    localStorage.removeItem(TOKEN_KEY);
    // Clear any potential cached user items from storage
    try {
      sessionStorage.clear();
    } catch {}
    setUser(null);
  }, []);

  useEffect(() => {
    const handleAuthExpired = (event) => {
      const currentToken = localStorage.getItem(TOKEN_KEY);
      if (currentToken && currentToken !== event.detail?.token) return;
      logout();
    };
    const handleStorageChange = (event) => {
      if (event.key === TOKEN_KEY && !event.newValue) logout();
    };
    window.addEventListener(AUTH_EXPIRED_EVENT, handleAuthExpired);
    window.addEventListener('storage', handleStorageChange);
    return () => {
      window.removeEventListener(AUTH_EXPIRED_EVENT, handleAuthExpired);
      window.removeEventListener('storage', handleStorageChange);
    };
  }, [logout]);

  const updateUser = useCallback((updatedUserData) => {
    setUser(updatedUserData);
  }, []);

  return (
    <AuthContext.Provider value={{ user, loading, login, register, logout, updateUser }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}
