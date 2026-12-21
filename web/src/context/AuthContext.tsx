import React, { createContext, useContext, useState, useEffect } from 'react';
import axios from 'axios';
import { API_ENDPOINTS } from '../constants/api';

export interface User {
  id: number;
  username: string;
  email: string;
  avatar_url?: string | null;
}

interface AuthContextType {
  user: User | null;
  token: string | null;
  loading: boolean;
  login: (usernameOrEmail: string, password: string) => Promise<void>;
  register: (username: string, email: string, password: string) => Promise<void>;
  logout: () => void;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(localStorage.getItem('focal_token'));
  const [loading, setLoading] = useState(true);

  // Only session restoration blocks the router. Forms manage their own pending state.
  useEffect(() => {
    if (!token || user) {
      setLoading(false);
      return;
    }
    axios.defaults.headers.common.Authorization = `Bearer ${token}`;
    const controller = new AbortController();
    void fetchProfile(controller.signal);
    return () => controller.abort();
  }, [token, user]);

  const fetchProfile = async (signal?: AbortSignal) => {
    try {
      const response = await axios.get(API_ENDPOINTS.ME, { signal, timeout: 30000 });
      if (!signal?.aborted && localStorage.getItem('focal_token') === token) {
        setUser(response.data);
      }
    } catch (error) {
      if (!signal?.aborted && localStorage.getItem('focal_token') === token &&
          axios.isAxiosError(error) && error.response?.status === 401) logout();
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  };

  const authenticate = async (url: string, fields: Record<string, string>) => {
    try {
      const { data } = await axios.post(url, fields, { timeout: 30000 });
      if (!data?.access_token || !data.user) throw new Error('Invalid server response');
      localStorage.setItem('focal_token', data.access_token);
      axios.defaults.headers.common.Authorization = `Bearer ${data.access_token}`;
      setToken(data.access_token);
      setUser(data.user);
    } catch (error) {
      if (axios.isAxiosError(error)) {
        const status = error.response?.status;
        if (!status || status >= 500 || status === 408) {
          throw new Error('Focal may be waking up or unreachable. Check your connection and try again in a moment.');
        }
        if (status === 401) throw new Error('Incorrect email, username or password.');
        if (status === 429) throw new Error('Too many attempts. Please wait and try again.');
        const detail = error.response?.data?.detail;
        if (typeof detail === 'string') throw new Error(detail);
        if (Array.isArray(detail)) throw new Error(detail.map(item => item.msg).join(' '));
      }
      throw new Error('Could not start your session. Please try again.');
    }
  };

  const login = (usernameOrEmail: string, password: string) =>
    authenticate(API_ENDPOINTS.LOGIN, { username_or_email: usernameOrEmail.trim(), password });

  const register = (username: string, email: string, password: string) =>
    authenticate(API_ENDPOINTS.REGISTER, { username: username.trim(), email: email.trim().toLowerCase(), password });

  const logout = () => {
    localStorage.removeItem('focal_token');
    localStorage.removeItem('focal_active_event');
    delete axios.defaults.headers.common['Authorization'];
    setToken(null);
    setUser(null);
    setLoading(false);
  };

  const refreshUser = async () => {
    if (token) {
      await fetchProfile();
    }
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        loading,
        login,
        register,
        logout,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuthContext() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuthContext must be used within an AuthProvider');
  }
  return context;
}
