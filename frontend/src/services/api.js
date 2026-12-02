import axios from "axios";

const ADMIN_TOKEN_STORAGE_KEY = "santamena_admin_token";

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL ?? "http://localhost:8000/api",
});

export function getStoredAdminToken() {
  try {
    return window.sessionStorage.getItem(ADMIN_TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setAdminToken(token) {
  if (token) {
    try {
      window.sessionStorage.setItem(ADMIN_TOKEN_STORAGE_KEY, token);
    } catch {
      // Ignore storage errors (e.g. private browsing restrictions)
    }
    api.defaults.headers.common.Authorization = `Bearer ${token}`;
    return;
  }
  try {
    window.sessionStorage.removeItem(ADMIN_TOKEN_STORAGE_KEY);
  } catch {
    // Ignore storage errors
  }
  delete api.defaults.headers.common.Authorization;
}

const initialToken = getStoredAdminToken();
if (initialToken) {
  api.defaults.headers.common.Authorization = `Bearer ${initialToken}`;
}

let unauthorizedHandler = null;

export function setUnauthorizedHandler(handler) {
  unauthorizedHandler = handler;
}

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const statusCode = error?.response?.status;
    const requestUrl = String(error?.config?.url ?? "");
    if (statusCode === 401 && !requestUrl.includes("/login") && unauthorizedHandler) {
      unauthorizedHandler();
    }
    return Promise.reject(error);
  }
);
