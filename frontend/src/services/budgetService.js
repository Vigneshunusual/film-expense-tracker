import api from "./api";

// =========================================
// GET PRODUCTION BUDGET OVERVIEW
// =========================================


// - api.get() → Sends a GET request.
// - productionId → Dynamically inserts the selected production ID.
// - await → Waits until the backend responds.
// - { signal } → Allows the request to be cancelled if needed.(An optional parameter used to cancel an ongoing request.)
// return response.data;  : he backend sends a response. Axios stores the response body inside response.data.
// We return that data so the React component can use it.
// In simple terms: Fetches the complete budget information for the selected production.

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
// CREATE CUSTOM DEPARTMENT
// =========================================

export const createCustomDepartment = async (
  productionId,
  name,
  description = ""
) => {
  const trimmedDescription =
    typeof description === "string" ? description.trim() : "";

    const payload = {
    name: name.trim(),
    ...(trimmedDescription ? { description: trimmedDescription } : {}),
  };

  const response = await api.post(
    `/productions/${productionId}/budgets/departments/`,
    payload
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