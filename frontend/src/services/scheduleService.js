import api from "./api";

// =========================================
// SCHEDULE QUERY KEYS
// =========================================

export const scheduleKeys = {
  all: ["schedules"],

  // Schedule list
  list: (productionId, includeArchived = false) => [
    "schedules",
    "list",
    productionId,
    includeArchived,
  ],

  // Schedule detail
  detail: (productionId, scheduleId) => [
    "schedules",
    "detail",
    productionId,
    scheduleId,
  ],

  // Schedule estimate summary
  estimateSummary: (productionId, scheduleId) => [
    "schedules",
    "estimate-summary",
    productionId,
    scheduleId,
  ],

  // Shooting day detail
  dayDetail: (productionId, scheduleId, dayId) => [
    "schedules",
    "day-detail",
    productionId,
    scheduleId,
    dayId,
  ],

  // Schedule revisions
  revisions: (productionId, scheduleId, filters = {}) => [
    "schedules",
    "revisions",
    productionId,
    scheduleId,
    filters,
  ],

  // Screen 4 — Global schedule library
  library: () => [
    "schedules",
    "library",
  ],

  // Screen 4 — Available departments
  availableDepartments: (productionId, search = "") => [
    "schedules",
    "available-departments",
    productionId,
    search,
  ],

  // Screen 4 — Department estimate detail
  dayDeptEstimate: (
    productionId,
    scheduleId,
    dayId,
    dayDeptId
  ) => [
    "schedules",
    "day-department-estimate",
    productionId,
    scheduleId,
    dayId,
    dayDeptId,
  ],

  // Screen 4 — Shared costs
  sharedCosts: (productionId, scheduleId) => [
    "schedules",
    "shared-costs",
    productionId,
    scheduleId,
  ],

  // Screen 4 — Production period & one-time costs
  periodCosts: (productionId, scheduleId) => [
    "schedules",
    "period-costs",
    productionId,
    scheduleId,
  ],

  periodCostDetail: (productionId, scheduleId, periodCostId) => [
    "schedules",
    "period-cost-detail",
    productionId,
    scheduleId,
    periodCostId,
  ],
};

// =========================================
// GET ALL SCHEDULES
// =========================================

export const listProductionSchedules = async (
  productionId,
  { includeArchived = false, signal } = {}
) => {
  const response = await api.get(
    `/productions/${productionId}/schedules/`,
    {
      params: includeArchived ? { include_archived: true } : {},
      signal,
    }
  );

  return response.data;
};

// =========================================
// GET SINGLE SCHEDULE
// =========================================

export const getScheduleDetail = async (
  productionId,
  scheduleId,
  { signal } = {}
) => {
  const response = await api.get(
    `/productions/${productionId}/schedules/${scheduleId}/`,
    { signal }
  );

  return response.data;
};

// =========================================
// CREATE SCHEDULE
// =========================================

export const createSchedule = async (
  productionId,
  scheduleData
) => {
  const response = await api.post(
    `/productions/${productionId}/schedules/`,
    scheduleData
  );

  return response.data;
};

// =========================================
// UPDATE SCHEDULE
// =========================================

export const updateSchedule = async (
  productionId,
  scheduleId,
  scheduleData
) => {
  const response = await api.patch(
    `/productions/${productionId}/schedules/${scheduleId}/`,
    scheduleData
  );

  return response.data;
};

// =========================================
// DELETE SCHEDULE
// =========================================

export const deleteSchedule = async (
  productionId,
  scheduleId
) => {
  const response = await api.delete(
    `/productions/${productionId}/schedules/${scheduleId}/`
  );

  return response.data;
};

// =========================================
// ADD EXTENSION SHOOTING DAYS
// =========================================

export const addExtensionShootingDays = async (
  productionId,
  scheduleId,
  {
    count,
    copy_structure_from_day_id = null,
    include_amounts = false,
  } = {}
) => {
  const numericCount = Number(count);

  if (
    !Number.isInteger(numericCount) ||
    numericCount < 1 ||
    numericCount > 30
  ) {
    throw new Error(
      "Extension day count must be a whole number between 1 and 30."
    );
  }

  const numericSourceDayId =
    copy_structure_from_day_id === null ||
    copy_structure_from_day_id === undefined
      ? null
      : Number(copy_structure_from_day_id);

  if (
    numericSourceDayId !== null &&
    (!Number.isInteger(numericSourceDayId) ||
      numericSourceDayId <= 0)
  ) {
    throw new Error("Invalid source shooting day.");
  }

  const payload = {
    count: numericCount,
    copy_structure_from_day_id: numericSourceDayId,
    include_amounts:
      numericSourceDayId !== null && Boolean(include_amounts),
  };

  const response = await api.post(
    `/productions/${productionId}/schedules/${scheduleId}/days/`,
    payload
  );

  return response.data;
};

// =========================================
// GET SHOOTING DAY DETAIL
// =========================================

export const getShootingDayDetail = async (
  productionId,
  scheduleId,
  dayId,
  { signal } = {}
) => {
  const response = await api.get(
    `/productions/${productionId}/schedules/${scheduleId}/days/${dayId}/`,
    { signal }
  );

  return response.data;
};

// =========================================
// UPDATE SHOOTING DAY
// =========================================

export const updateShootingDay = async (
  productionId,
  scheduleId,
  dayId,
  payload
) => {
  const response = await api.patch(
    `/productions/${productionId}/schedules/${scheduleId}/days/${dayId}/`,
    payload
  );

  return response.data;
};

// =========================================
// DELETE SHOOTING DAY
// SCREEN 2 — RETAINED
// =========================================

export const deleteShootingDay = async (
  productionId,
  scheduleId,
  dayId
) => {
  const response = await api.delete(
    `/productions/${productionId}/schedules/${scheduleId}/days/${dayId}/`
  );

  return response.data;
};

// =========================================
// UPDATE OPTIONAL SHOOTING INFORMATION
// =========================================

export const updateShootingDayInfo = async (
  productionId,
  scheduleId,
  dayId,
  payload
) => {
  const response = await api.patch(
    `/productions/${productionId}/schedules/${scheduleId}/days/${dayId}/shooting-info/`,
    payload
  );

  return response.data;
};

// =========================================
// GET SCHEDULE ESTIMATE SUMMARY
// =========================================

export const getScheduleEstimateSummary = async (
  productionId,
  scheduleId,
  { signal } = {}
) => {
  const response = await api.get(
    `/productions/${productionId}/schedules/${scheduleId}/estimate-summary/`,
    { signal }
  );

  return response.data;
};

// =========================================
// LIST SCHEDULE ESTIMATE REVISIONS
// =========================================

export const listScheduleRevisions = async (
  productionId,
  scheduleId,
  {
    shootingDayId,
    dayDepartmentId,
    estimateItemId,
    periodCostId,
    signal,
  } = {}
) => {
  const params = {};

  if (shootingDayId != null) {
    params.shooting_day_id = Number(shootingDayId);
  }

  if (dayDepartmentId != null) {
    params.day_department_id = Number(dayDepartmentId);
  }

  if (estimateItemId != null) {
    params.estimate_item_id = Number(estimateItemId);
  }

  if (periodCostId != null) {
    params.period_cost_id = Number(periodCostId);
  }

  const response = await api.get(
    `/productions/${productionId}/schedules/${scheduleId}/revisions/`,
    { params, signal }
  );

  return response.data;
};

// =========================================
// SCREEN 4 — SCHEDULE DEPARTMENT LIBRARY
// =========================================

// GET GLOBAL SCHEDULE LIBRARY

export const getScheduleLibrary = async ({ signal } = {}) => {
  const response = await api.get("/schedules/library/", {
    signal,
  });

  return response.data;
};

// =========================================
// LIST AVAILABLE SCHEDULE DEPARTMENTS
// =========================================

export const listAvailableScheduleDepartments = async (
  productionId,
  {
    search,
    signal,
  } = {}
) => {
  const params = {};

  if (search?.trim()) {
    params.search = search.trim();
  }

  const response = await api.get(
    `/productions/${productionId}/schedules/departments/`,
    {
      params,
      signal,
    }
  );

  return response.data;
};

// =========================================
// CREATE PRODUCTION CUSTOM DEPARTMENT
// =========================================

export const createScheduleCustomDepartment = async (
  productionId,
  payload
) => {
  const response = await api.post(
    `/productions/${productionId}/schedules/departments/`,
    payload
  );

  return response.data;
};

// =========================================
// LIST PRODUCTION CUSTOM SUBCATEGORIES
// =========================================

export const listProductionCustomSubcategories = async (
  productionId,
  {
    search,
    departmentId,
    signal,
  } = {}
) => {
  const params = {};

  if (search?.trim()) {
    params.search = search.trim();
  }

  if (departmentId != null) {
    params.department_id = Number(departmentId);
  }

  const response = await api.get(
    `/productions/${productionId}/schedules/custom-subcategories/`,
    {
      params,
      signal,
    }
  );

  return response.data;
};

// =========================================
// CREATE PRODUCTION CUSTOM SUBCATEGORY
// =========================================

export const createProductionCustomSubcategory = async (
  productionId,
  payload
) => {
  const response = await api.post(
    `/productions/${productionId}/schedules/custom-subcategories/`,
    payload
  );

  return response.data;
};

// =========================================
// ADD DEPARTMENT TO SHOOTING DAY
// =========================================

export const addDayDepartment = async (
  productionId,
  scheduleId,
  dayId,
  payload
) => {
  const response = await api.post(
    `/productions/${productionId}/schedules/${scheduleId}/days/${dayId}/departments/`,
    payload
  );

  return response.data;
};

// =========================================
// REMOVE DEPARTMENT FROM SHOOTING DAY
// =========================================

export const removeDayDepartment = async (
  productionId,
  scheduleId,
  dayId,
  dayDepartmentId
) => {
  const response = await api.delete(
    `/productions/${productionId}/schedules/${scheduleId}/days/${dayId}/departments/${dayDepartmentId}/`
  );

  return response.data;
};

// =========================================
// GET DAY DEPARTMENT ESTIMATE
// =========================================

export const getDayDepartmentEstimate = async (
  productionId,
  scheduleId,
  dayId,
  dayDepartmentId,
  { signal } = {}
) => {
  const response = await api.get(
    `/productions/${productionId}/schedules/${scheduleId}/days/${dayId}/departments/${dayDepartmentId}/estimate/`,
    { signal }
  );

  return response.data;
};

// =========================================
// SAVE DAY DEPARTMENT ESTIMATE
// FULL REPLACEMENT — PUT
// =========================================

export const saveDayDepartmentEstimate = async (
  productionId,
  scheduleId,
  dayId,
  dayDepartmentId,
  payload
) => {
  const response = await api.put(
    `/productions/${productionId}/schedules/${scheduleId}/days/${dayId}/departments/${dayDepartmentId}/estimate/`,
    payload
  );

  return response.data;
};

// =========================================
// ADD DEPARTMENT SUBCATEGORY TO SHOOTING DAY
// =========================================

export const addDayDepartmentSubcategory = async (
  productionId,
  scheduleId,
  dayId,
  dayDepartmentId,
  payload
) => {
  const response = await api.post(
    `/productions/${productionId}/schedules/${scheduleId}/days/${dayId}/departments/${dayDepartmentId}/subcategories/`,
    payload
  );

  return response.data;
};

// =========================================
// DELETE DEPARTMENT SUBCATEGORY
// =========================================

export const deleteDayDepartmentSubcategory = async (
  productionId,
  scheduleId,
  dayId,
  dayDepartmentId,
  subcategoryId
) => {
  const response = await api.delete(
    `/productions/${productionId}/schedules/${scheduleId}/days/${dayId}/departments/${dayDepartmentId}/subcategories/${subcategoryId}/`
  );

  return response.data;
};

// =========================================
// SUBCATEGORY CUSTOM FIELDS (+ ADD FIELD)
// =========================================

export const addSubcategoryCustomField = async (
  productionId,
  scheduleId,
  dayId,
  dayDepartmentId,
  subcategoryId,
  payload
) => {
  const response = await api.post(
    `/productions/${productionId}/schedules/${scheduleId}/days/${dayId}/departments/${dayDepartmentId}/subcategories/${subcategoryId}/custom-fields/`,
    payload
  );

  return response.data;
};

export const updateSubcategoryCustomField = async (
  productionId,
  scheduleId,
  dayId,
  dayDepartmentId,
  subcategoryId,
  fieldKey,
  payload
) => {
  const response = await api.patch(
    `/productions/${productionId}/schedules/${scheduleId}/days/${dayId}/departments/${dayDepartmentId}/subcategories/${subcategoryId}/custom-fields/${encodeURIComponent(fieldKey)}/`,
    payload
  );

  return response.data;
};

export const deleteSubcategoryCustomField = async (
  productionId,
  scheduleId,
  dayId,
  dayDepartmentId,
  subcategoryId,
  fieldKey
) => {
  const response = await api.delete(
    `/productions/${productionId}/schedules/${scheduleId}/days/${dayId}/departments/${dayDepartmentId}/subcategories/${subcategoryId}/custom-fields/${encodeURIComponent(fieldKey)}/`
  );

  return response.data;
};

// =========================================
// CREATE ESTIMATE ITEM
// =========================================

export const createEstimateItem = async (
  productionId,
  scheduleId,
  dayId,
  dayDepartmentId,
  subcategoryId,
  payload
) => {
  const response = await api.post(
    `/productions/${productionId}/schedules/${scheduleId}/days/${dayId}/departments/${dayDepartmentId}/subcategories/${subcategoryId}/items/`,
    payload
  );

  return response.data;
};

// =========================================
// UPDATE ESTIMATE ITEM
// =========================================

export const updateEstimateItem = async (
  productionId,
  scheduleId,
  dayId,
  dayDepartmentId,
  itemId,
  payload
) => {
  const response = await api.patch(
    `/productions/${productionId}/schedules/${scheduleId}/days/${dayId}/departments/${dayDepartmentId}/items/${itemId}/`,
    payload
  );

  return response.data;
};

// =========================================
// DELETE ESTIMATE ITEM
// =========================================

export const deleteEstimateItem = async (
  productionId,
  scheduleId,
  dayId,
  dayDepartmentId,
  itemId
) => {
  const response = await api.delete(
    `/productions/${productionId}/schedules/${scheduleId}/days/${dayId}/departments/${dayDepartmentId}/items/${itemId}/`
  );

  return response.data;
};

// =========================================
// SCREEN 4 — SHARED COSTS
// =========================================

// LIST SHARED COSTS

export const listSharedCosts = async (
  productionId,
  scheduleId,
  { signal } = {}
) => {
  const response = await api.get(
    `/productions/${productionId}/schedules/${scheduleId}/shared-costs/`,
    { signal }
  );

  return response.data;
};

// =========================================
// GET SINGLE SHARED COST
// =========================================

export const getSharedCostDetail = async (
  productionId,
  scheduleId,
  sharedCostId,
  { signal } = {}
) => {
  const response = await api.get(
    `/productions/${productionId}/schedules/${scheduleId}/shared-costs/${sharedCostId}/`,
    { signal }
  );

  return response.data;
};

// =========================================
// CREATE SHARED COST
// =========================================

export const createSharedCost = async (
  productionId,
  scheduleId,
  payload
) => {
  const response = await api.post(
    `/productions/${productionId}/schedules/${scheduleId}/shared-costs/`,
    payload
  );

  return response.data;
};

// =========================================
// UPDATE SHARED COST
// =========================================

export const updateSharedCost = async (
  productionId,
  scheduleId,
  sharedCostId,
  payload
) => {
  const response = await api.patch(
    `/productions/${productionId}/schedules/${scheduleId}/shared-costs/${sharedCostId}/`,
    payload
  );

  return response.data;
};

// =========================================
// DELETE SHARED COST
// =========================================

export const deleteSharedCost = async (
  productionId,
  scheduleId,
  sharedCostId
) => {
  const response = await api.delete(
    `/productions/${productionId}/schedules/${scheduleId}/shared-costs/${sharedCostId}/`
  );

  return response.data;
};

// =========================================
// PHASE 2 — BULK REPEAT ESTIMATE ITEM
// (WORKFLOW A & WORKFLOW B)
// =========================================

export const bulkRepeatEstimateItem = async (
  productionId,
  scheduleId,
  payload
) => {
  const response = await api.post(
    `/productions/${productionId}/schedules/${scheduleId}/items/bulk-repeat/`,
    payload
  );

  return response.data;
};

// =========================================
// PHASE 1 / 1B — PRODUCTION PERIOD & ONE-TIME COSTS
// =========================================

export const listPeriodCosts = async (
  productionId,
  scheduleId,
  { signal } = {}
) => {
  const response = await api.get(
    `/productions/${productionId}/schedules/${scheduleId}/period-costs/`,
    { signal }
  );

  return response.data;
};

export const getPeriodCostDetail = async (
  productionId,
  scheduleId,
  periodCostId,
  { signal } = {}
) => {
  const response = await api.get(
    `/productions/${productionId}/schedules/${scheduleId}/period-costs/${periodCostId}/`,
    { signal }
  );

  return response.data;
};

export const createPeriodCost = async (
  productionId,
  scheduleId,
  payload
) => {
  const response = await api.post(
    `/productions/${productionId}/schedules/${scheduleId}/period-costs/`,
    payload
  );

  return response.data;
};

export const updatePeriodCost = async (
  productionId,
  scheduleId,
  periodCostId,
  payload
) => {
  const response = await api.patch(
    `/productions/${productionId}/schedules/${scheduleId}/period-costs/${periodCostId}/`,
    payload
  );

  return response.data;
};

export const deletePeriodCost = async (
  productionId,
  scheduleId,
  periodCostId,
  { reason = "" } = {}
) => {
  const response = await api.delete(
    `/productions/${productionId}/schedules/${scheduleId}/period-costs/${periodCostId}/`,
    reason ? { data: { reason } } : undefined
  );

  return response.data;
};

export const extendPeriodCost = async (
  productionId,
  scheduleId,
  periodCostId,
  payload
) => {
  const response = await api.post(
    `/productions/${productionId}/schedules/${scheduleId}/period-costs/${periodCostId}/extend/`,
    payload
  );

  return response.data;
};

export const applyExtensionImpact = async (
  productionId,
  scheduleId,
  payload
) => {
  const response = await api.post(
    `/productions/${productionId}/schedules/${scheduleId}/extension-impact/apply/`,
    payload
  );

  return response.data;
};

// =========================================
// ARCHIVE / RESTORE
// RETAINED FOR FUTURE RELEASE
// =========================================

// export const archiveSchedule = async (productionId, scheduleId) => {
//   const response = await api.post(
//     `/productions/${productionId}/schedules/${scheduleId}/archive/`
//   );
//   return response.data;
// };

// export const restoreSchedule = async (productionId, scheduleId) => {
//   const response = await api.post(
//     `/productions/${productionId}/schedules/${scheduleId}/restore/`
//   );
//   return response.data;
// };