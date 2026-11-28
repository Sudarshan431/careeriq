const TOKEN_KEY = "careeriq_token";
const REFRESH_KEY = "careeriq_refresh";

// Tokens live in localStorage (simple SPA setup). Trade-off: readable by any script on the page, so the app avoids
// innerHTML / third-party scripts and the backend sends strict security headers. Refresh tokens rotate on every use.
export const getToken = () => localStorage.getItem(TOKEN_KEY);
export const setToken = (token: string) => localStorage.setItem(TOKEN_KEY, token);
export const getRefreshToken = () => localStorage.getItem(REFRESH_KEY);
export const setRefreshToken = (token: string) => localStorage.setItem(REFRESH_KEY, token);
export const clearToken = () => {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(REFRESH_KEY);
};
