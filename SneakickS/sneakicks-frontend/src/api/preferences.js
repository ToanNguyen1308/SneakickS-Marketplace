import api from "./axios";

export const getMyPreferences = () => api.get("/api/users/me/preferences");

export const saveMyPreferences = (body) => api.put("/api/users/me/preferences", body);
