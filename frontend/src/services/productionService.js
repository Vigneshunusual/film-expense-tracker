import api from "./api";

// =========================================
// GET ALL PRODUCTIONS
// =========================================

export const getProductions = async () => {
  const response = await api.get("/productions/");
  return response.data;
};

// =========================================
// GET SINGLE PRODUCTION
// =========================================

export const getProduction = async (productionId) => {
  const response = await api.get(
    `/productions/${productionId}/`
  );

  return response.data;
};

// =========================================
// CREATE PRODUCTION
// =========================================

export const createProduction = async (productionData) => {
  const response = await api.post(
    "/productions/",
    productionData
  );

  return response.data;
};

// =========================================
// UPDATE PRODUCTION
// =========================================

export const updateProduction = async (
  productionId,
  productionData
) => {
  const response = await api.patch(
    `/productions/${productionId}/`,
    productionData
  );

  return response.data;
};

// =========================================
// ACTIVATE PRODUCTION
// =========================================

export const activateProduction = async (productionId) => {
  const response = await api.post(
    `/productions/${productionId}/activate/`
  );

  return response.data;
};

// =========================================
// COMPLETE PRODUCTION
// =========================================

export const completeProduction = async (productionId) => {
  const response = await api.post(
    `/productions/${productionId}/complete/`
  );

  return response.data;
};

// =========================================
// ARCHIVE PRODUCTION
// =========================================

export const archiveProduction = async (productionId) => {
  const response = await api.post(
    `/productions/${productionId}/archive/`
  );

  return response.data;
};

// =========================================
// RESTORE PRODUCTION
// =========================================

export const restoreProduction = async (productionId) => {
  const response = await api.post(
    `/productions/${productionId}/restore/`
  );

  return response.data;
};