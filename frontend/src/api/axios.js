import axios from 'axios';

// En production, l'application est servie derrière le même domaine que l'API
// (Ingress Kubernetes /api). En développement, on appelle Django directement.
const configuredBaseUrl = process.env.REACT_APP_API_URL;
const defaultBaseUrl =
  process.env.NODE_ENV === 'production'
    ? '/api'
    : 'http://127.0.0.1:8000/api';

export const BASE_URL = (configuredBaseUrl || defaultBaseUrl).replace(/\/+$/, '');

const jsonHeaders = {
  'Content-Type': 'application/json',
};

export const publicAxios = axios.create({
  baseURL: BASE_URL,
  headers: jsonHeaders,
});

export const privateAxios = axios.create({
  baseURL: BASE_URL,
  headers: jsonHeaders,
});

const clearSessionAndRedirect = () => {
  localStorage.removeItem('access_token');
  localStorage.removeItem('refresh_token');
  if (!window.location.pathname.startsWith('/login')) {
    window.location.assign('/login');
  }
};

let refreshPromise = null;

const refreshAccessToken = () => {
  if (!refreshPromise) {
    const refreshToken = localStorage.getItem('refresh_token');
    if (!refreshToken) {
      return Promise.reject(new Error('Aucun refresh token disponible.'));
    }

    refreshPromise = publicAxios
      .post('/auth/token/refresh/', { refresh: refreshToken })
      .then((response) => {
        const newAccessToken = response.data.access;
        localStorage.setItem('access_token', newAccessToken);
        return newAccessToken;
      })
      .finally(() => {
        refreshPromise = null;
      });
  }
  return refreshPromise;
};

// Intercepteur de requête : ajoute le jeton d'accès aux appels privés.
privateAxios.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('access_token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// Intercepteur de réponse : tente un seul refresh (mutualisé) sur erreur 401.
privateAxios.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config;
    const isUnauthorized = error.response?.status === 401;

    if (!isUnauthorized || !originalRequest || originalRequest._retry) {
      return Promise.reject(error);
    }

    originalRequest._retry = true;

    try {
      const newAccessToken = await refreshAccessToken();
      originalRequest.headers.Authorization = `Bearer ${newAccessToken}`;
      return privateAxios(originalRequest);
    } catch (refreshError) {
      clearSessionAndRedirect();
      return Promise.reject(refreshError);
    }
  }
);
