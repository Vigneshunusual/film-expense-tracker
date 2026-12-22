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
      params: includeArchived
        ? { include_archived: true }
        : {},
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
  count,
  copyStructureFromDayId = null
) => {
  const numericCount = Number(count);

  if (!Number.isInteger(numericCount) || numericCount < 1) {
    throw new Error(
      "Extension day count must be a positive whole number."
    );
  }

  const payload = {
    count: numericCount,
  };

  if (copyStructureFromDayId !== null) {
    payload.copy_structure_from_day_id = copyStructureFromDayId;
  }

  const response = await api.post(
    `/productions/${productionId}/schedules/${scheduleId}/days/`,
    payload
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
// ARCHIVE SCHEDULE
// =========================================

// export const archiveSchedule = async (
//   productionId,
//   scheduleId
// ) => {
//   const response = await api.post(
//     `/productions/${productionId}/schedules/${scheduleId}/archive/`
//   );

//   return response.data;
// };

// =========================================
// RESTORE SCHEDULE
// =========================================

// export const restoreSchedule = async (
//   productionId,
//   scheduleId
// ) => {
//   const response = await api.post(
//     `/productions/${productionId}/schedules/${scheduleId}/restore/`
//   );

//   return response.data;
// };