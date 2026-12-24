import api from "./api";

// =========================================
// SCHEDULE QUERY KEYS
// =========================================

export const scheduleKeys = {
  all: ["schedules"],

  list: (productionId, includeArchived = false) => [
    "schedules",
    "list",
    productionId,
    includeArchived,
  ],

  detail: (productionId, scheduleId) => [
    "schedules",
    "detail",
    productionId,
    scheduleId,
  ],

  estimateSummary: (productionId, scheduleId) => [
    "schedules",
    "estimate-summary",
    productionId,
    scheduleId,
  ],

  dayDetail: (productionId, scheduleId, dayId) => [
    "schedules",
    "day-detail",
    productionId,
    scheduleId,
    dayId,
  ],

  revisions: (productionId, scheduleId, filters = {}) => [
    "schedules",
    "revisions",
    productionId,
    scheduleId,
    filters,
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

export const createSchedule = async (productionId, scheduleData) => {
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

export const deleteSchedule = async (productionId, scheduleId) => {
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

  const response = await api.get(
    `/productions/${productionId}/schedules/${scheduleId}/revisions/`,
    { params, signal }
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