import api from "./api";

// =========================================
// GET PRODUCTION BUDGET OVERVIEW
// =========================================

export const getProductionBudgetOverview = async (
  productionId,
  { signal } = {}
) => {
  const response = await api.get(
    `/productions/${productionId}/budgets/`,
    { signal }
  );

  return response.data;
};

// =========================================
// LIST PRODUCTION DEPARTMENTS
// ACTIVE & INACTIVE
// =========================================

export const listProductionDepartments = async (
  productionId,
  { signal } = {}
) => {
  const response = await api.get(
    `/productions/${productionId}/budgets/departments/`,
    { signal }
  );

  return response.data;
};

// =========================================
// SELECT BUILT-IN DEPARTMENT
// =========================================

export const selectBuiltinDepartment = async (
  productionId,
  departmentTemplateId
) => {
  const response = await api.post(
    `/productions/${productionId}/budgets/departments/`,
    {
      department_template_id: departmentTemplateId,
    }
  );

  return response.data;
};

// =========================================
// CUSTOM DEPARTMENT IDENTITIES (PRODUCTION-SCOPED)
// =========================================

export const listCustomDepartments = async (
  productionId,
  { includeInactive = false, signal } = {}
) => {
  const response = await api.get(
    `/productions/${productionId}/budgets/custom-departments/`,
    {
      params: includeInactive ? { include_inactive: true } : undefined,
      signal,
    }
  );

  return response.data;
};

export const createCustomDepartment = async (productionId, input) => {
  const payload =
    typeof input === "string"
      ? { name: input.trim() }
      : {
          name: (input?.name || "").trim(),
          ...(input?.code ? { code: input.code.trim().toUpperCase() } : {}),
          ...(input?.description !== undefined
            ? { description: String(input.description || "").trim() }
            : {}),
          ...(input?.initial_amount !== undefined &&
          input?.initial_amount !== null &&
          String(input.initial_amount).trim() !== ""
            ? { initial_amount: String(input.initial_amount).trim() }
            : {}),
        };

  const response = await api.post(
    `/productions/${productionId}/budgets/custom-departments/`,
    payload
  );

  return response.data;
};

export const updateCustomDepartment = async (
  productionId,
  customDepartmentId,
  { name, description } = {}
) => {
  const payload = {};
  if (typeof name === "string") {
    payload.name = name.trim();
  }
  if (typeof description === "string") {
    payload.description = description.trim();
  }

  const response = await api.patch(
    `/productions/${productionId}/budgets/custom-departments/${customDepartmentId}/`,
    payload
  );

  return response.data;
};

export const deactivateCustomDepartment = async (
  productionId,
  customDepartmentId
) => {
  const response = await api.delete(
    `/productions/${productionId}/budgets/custom-departments/${customDepartmentId}/`
  );

  return response.data;
};

export const restoreCustomDepartment = async (
  productionId,
  customDepartmentId
) => {
  const response = await api.post(
    `/productions/${productionId}/budgets/custom-departments/${customDepartmentId}/restore/`
  );

  return response.data;
};

// =========================================
// UPDATE PRODUCTION-SPECIFIC BUILT-IN DESCRIPTION
// =========================================

export const updateBuiltinDepartmentDescription = async (
  productionId,
  departmentTemplateId,
  description = ""
) => {
  const trimmedDescription =
    typeof description === "string" ? description.trim() : "";

  const response = await api.patch(
    `/productions/${productionId}/budgets/builtin-departments/${departmentTemplateId}/`,
    {
      description: trimmedDescription,
    }
  );

  return response.data;
};

export const deactivateBuiltinDepartment = async (
  productionId,
  departmentTemplateId
) => {
  const response = await api.delete(
    `/productions/${productionId}/budgets/builtin-departments/${departmentTemplateId}/`
  );

  return response.data;
};

export const restoreBuiltinDepartment = async (
  productionId,
  departmentTemplateId
) => {
  const response = await api.post(
    `/productions/${productionId}/budgets/builtin-departments/${departmentTemplateId}/restore/`
  );

  return response.data;
};

// =========================================
// UPDATE DEPARTMENT DESCRIPTION
// =========================================

export const updateDepartmentDescription = async (
  productionId,
  departmentId,
  description = ""
) => {
  const trimmedDescription =
    typeof description === "string" ? description.trim() : "";

  const response = await api.patch(
    `/productions/${productionId}/budgets/departments/${departmentId}/`,
    {
      description: trimmedDescription,
    }
  );

  return response.data;
};

// =========================================
// SOFT-DELETE PRODUCTION DEPARTMENT
// =========================================

export const deleteProductionDepartment = async (
  productionId,
  departmentId
) => {
  const response = await api.delete(
    `/productions/${productionId}/budgets/departments/${departmentId}/`
  );

  return response.data;
};

// =========================================
// RESTORE INACTIVE PRODUCTION DEPARTMENT
// =========================================

export const restoreProductionDepartment = async (
  productionId,
  departmentId
) => {
  const response = await api.post(
    `/productions/${productionId}/budgets/departments/${departmentId}/restore/`
  );

  return response.data;
};

// =========================================
// SAVE DEPARTMENT BUDGET ALLOCATIONS
// =========================================

export const saveProductionBudgets = async (
  productionId,
  departments
) => {
  const response = await api.patch(
    `/productions/${productionId}/budgets/`,
    {
      departments,
    }
  );

  return response.data;
};