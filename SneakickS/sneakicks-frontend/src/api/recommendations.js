import api from "./axios";

export const getTrending = (params = {}) =>
  api.get("/api/recommendations/trending", { params });

export const getSimilar = (id, params = {}) =>
  api.get(`/api/recommendations/similar/${id}`, { params });

export const getRecentlyViewed = (params = {}) =>
  api.get("/api/recommendations/recently-viewed", { params });

export const getForYou = (params = {}) =>
  api.get("/api/recommendations/for-you", { params });

export const getAlsoViewed = (id, params = {}) =>
  api.get(`/api/recommendations/also-viewed/${id}`, { params });
