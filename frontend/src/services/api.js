
import axios from "axios"; 
// We import Axios so React can communicate with our Django backend.


// ================================
// API BASE URL
// ================================

// Default backend URL used when no environment variable is configured.
const DEFAULT_API_BASE_URL = "http://localhost:8000/api";

// Reads the backend URL from frontend/.env.
// Example: VITE_API_BASE_URL=http://localhost:8000/api
// This allows us to change the backend URL during deployment
// without modifying our JavaScript code.

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || DEFAULT_API_BASE_URL
).replace(/\/+$/, "");
// Removes any trailing slash from the API URL to avoid incorrect URLs.


// ================================
// MEDIA URL HELPER
// ================================

// Gets the backend website origin from the API URL.
// Example: http://localhost:8000/api becomes http://localhost:8000

function getMediaOrigin() {
  try {
    return new URL(API_BASE_URL, window.location.origin).origin;
  } catch {
    return window.location.origin;
  }
}


// Converts a backend media path into a complete URL.
// We need this to display production posters and other uploaded files.

export function getMediaUrl(mediaPath) {

  // If no media path is provided, return an empty string.
  if (!mediaPath || typeof mediaPath !== "string") {
    return "";
  }

  const trimmed = mediaPath.trim();

  if (!trimmed) {
    return "";
  }

  // If the URL is already complete, preserve it.
  // blob: and data: URLs are used for local image previews.
  if (
    trimmed.startsWith("http://") ||
    trimmed.startsWith("https://") ||
    trimmed.startsWith("blob:") ||
    trimmed.startsWith("data:")
  ) {
    return trimmed;
  }

  // Ensure the media path starts with a slash.
  const normalizedPath = trimmed.startsWith("/")
    ? trimmed
    : `/${trimmed}`;

  // Combine the backend origin with the media path.
  return `${getMediaOrigin()}${normalizedPath}`;
}


// ================================
// AXIOS INSTANCE
// ================================

// We create our own Axios object called api.
// All API requests made using this object will use these settings.

const api = axios.create({

  baseURL: API_BASE_URL,
  // All API requests start with our configured Django API URL.

  withCredentials: true,
  // Browser automatically sends and receives cookies.
  // Our HttpOnly access and refresh token cookies are handled by the browser.

  xsrfCookieName: "csrftoken",
  // Tells Axios which cookie contains the CSRF token.

  xsrfHeaderName: "X-CSRFToken",
  // Tells Axios which header name to use when sending the CSRF token.

  withXSRFToken: true,
  // Allows Axios to include the CSRF token in the request header.
});


// ================================
// CSRF REQUEST INTERCEPTOR
// ================================

// Runs BEFORE every API request.
//
// Flow:
// Read CSRF cookie → Add CSRF header → Send request to Django.

function getCookieValue(name) {

  // Check whether document and browser cookies are available.
  if (typeof document === "undefined" || !document.cookie) {
    return "";
  }

  // Create the cookie prefix.
  // Example: csrftoken=
  const prefix = `${name}=`;

  // Read all cookies and find the requested cookie.
  const cookieRow = document.cookie
    .split("; ")
    .find((row) => row.startsWith(prefix));

  // If the cookie does not exist, return an empty string.
  if (!cookieRow) {
    return "";
  }

  // Extract and decode the cookie value.
  return decodeURIComponent(cookieRow.slice(prefix.length));
}


// Axios request interceptor.
// This runs before Axios sends the request to Django.

api.interceptors.request.use((config) => {

  // Read the CSRF token from the browser cookie.
  const csrfToken = getCookieValue("csrftoken");

  if (csrfToken) {

    // Make sure request headers exist.
    config.headers = config.headers || {};

    // Add the CSRF token to the request header.
    config.headers["X-CSRFToken"] = csrfToken;
  }

  // Allow Axios to continue sending the request.
  return config;
});


// ================================
// RESPONSE INTERCEPTOR
// 401 REFRESH & RETRY
// ================================

// This interceptor runs AFTER every API response.
//
// Successful response → Return the response normally.
// Error response → Check whether Django returned 401.
//
// 401 means the request is unauthorized.
// If the access token has expired, we try to refresh it.


// These authentication endpoints should NOT trigger another refresh request.

const AUTH_SKIP_REFRESH_PATHS = [
  "/auth/refresh/",
  "/auth/login/",
  "/auth/register/",
  "/auth/csrf/",
];


// Stores the currently running refresh request.
//
// Why do we need this?
// Imagine five API requests receive 401 at the same time.
// Without this variable, all five requests could call the refresh API.
//
// With refreshPromise, all five requests share ONE refresh request.

let refreshPromise = null;


// Checks whether the request URL belongs to an authentication endpoint
// that should not trigger another refresh request.

function shouldSkipRefresh(requestUrl = "") {

  return AUTH_SKIP_REFRESH_PATHS.some((path) =>
    requestUrl.includes(path)
  );
}


// Checks whether the user is currently on a public authentication page.
//
// Public pages:
// Login
// Register
// Invitation pages
//
// We should not unnecessarily redirect users who are already
// visiting these pages.

function isPublicAuthPage(pathname = "") {

  return (
    pathname === "/login" ||
    pathname === "/register" ||
    pathname.startsWith("/invitations/")
  );
}


// ================================
// RESPONSE INTERCEPTOR LOGIC
// ================================

api.interceptors.response.use(

  // --------------------------------
  // SUCCESSFUL RESPONSE
  // --------------------------------

  (response) => {

    // If Django returns a successful response,
    // return it normally to the component that made the request.

    return response;
  },


  // --------------------------------
  // ERROR RESPONSE
  // --------------------------------

  async (error) => {

    // Save the original request that failed.
    // We need it later to retry the same request.

    const originalRequest = error.config;

    // Get the URL of the failed request.
    const requestUrl = originalRequest?.url || "";


    // --------------------------------
    // CHECK WHETHER TOKEN REFRESH IS NEEDED
    // --------------------------------

    if (
      error.response?.status === 401 &&
      originalRequest &&
      !originalRequest._retry &&
      !shouldSkipRefresh(requestUrl)
    ) {

      // Check 1: Django returned 401.
      // Check 2: The original request exists.
      // Check 3: This request has not already been retried.
      // Check 4: This is not a login, register, CSRF or refresh request.


      // Mark the original request as retried.
      // This prevents an infinite refresh-and-retry loop.

      originalRequest._retry = true;


      try {

        // --------------------------------
        // REFRESH ACCESS TOKEN
        // --------------------------------

        // If no refresh request is currently running,
        // start a new refresh request.

        if (!refreshPromise) {

          refreshPromise = api.post("/auth/refresh/").finally(() => {

            // Once the refresh request finishes,
            // reset refreshPromise so future requests can refresh again.

            refreshPromise = null;
          });
        }


        // Wait for the existing refresh request to complete.
        // If multiple requests received 401, they all wait for this
        // same refresh request instead of creating separate requests.

        await refreshPromise;


        // --------------------------------
        // RETRY ORIGINAL REQUEST
        // --------------------------------

        // Django has refreshed the access token cookie.
        // The browser automatically sends the updated HttpOnly cookie.
        //
        // Now retry the original failed request.

        return api(originalRequest);

      }


      // --------------------------------
      // REFRESH FAILED
      // --------------------------------

      catch (refreshError) {

        // If refresh fails, the user may need to log in again.
        //
        // But do not redirect if the user is already on a public page.

        if (
          typeof window !== "undefined" &&
          !isPublicAuthPage(window.location.pathname)
        ) {

          // Redirect the user to the login page.

          window.location.href = "/login";
        }

        // Return the refresh error.
        return Promise.reject(refreshError);
      }
    }


    // If the error is not eligible for token refresh,
    // return the original error to the component.

    return Promise.reject(error);
  }
);


// ================================
// EXPORT AXIOS INSTANCE
// ================================

// Other frontend files can import this api object
// to communicate with our Django backend.

export default api;
