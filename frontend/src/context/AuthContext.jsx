import React, { createContext, useContext, useState } from 'react';
import { jwtDecode } from 'jwt-decode';
import { publicAxios } from '../api/axios';

const AuthContext = createContext();

export const useAuth = () => useContext(AuthContext);

const decodeRoleFromToken = (token) => {
  try {
    const payload = jwtDecode(token);
    return payload.role || null;
  } catch (error) {
    return null;
  }
};

export const AuthProvider = ({ children }) => {
  const [isAuthenticated, setIsAuthenticated] = useState(
    () => !!localStorage.getItem('access_token')
  );
  const [userRole, setUserRole] = useState(() => {
    const token = localStorage.getItem('access_token');
    return token ? decodeRoleFromToken(token) : null;
  });

  const login = async (username, password) => {
    try {
      const response = await publicAxios.post('/auth/login/', {
        username,
        password,
      });

      localStorage.setItem('access_token', response.data.access);
      localStorage.setItem('refresh_token', response.data.refresh);

      setIsAuthenticated(true);
      setUserRole(decodeRoleFromToken(response.data.access));

      return true;
    } catch (error) {
      setIsAuthenticated(false);
      setUserRole(null);
      throw error;
    }
  };

  const logout = () => {
    localStorage.removeItem('access_token');
    localStorage.removeItem('refresh_token');
    setIsAuthenticated(false);
    setUserRole(null);
    window.location.href = '/login';
  };

  const value = {
    isAuthenticated,
    userRole,
    login,
    logout,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};
