import api from "./api";

// =========================================
// REACT QUERY KEYS
// =========================================

export const scheduleKeys = {
  all: ["schedules"],

  list: (productionId, includeArchived = false) => [
    "schedules",
    "list",
    Number(productionId),
    Boolean(includeArchived),
  ],

  detail: (productionId, scheduleId) => [
    "schedules",
    "detail",
    Number(productionId),
    Number(scheduleId),
  ],
};

// =========================================
// GET ALL SCHEDULES FOR A PRODUCTION
// =========================================

export const listProductionSchedules = async (productionId,
  { includeArchived = false, signal } = {}
) => {
  const response = await api.get(
    `/productions/${productionId}/schedules/`,
    {
      params: includeArchived
        ? { include_archived: true }
        : undefined,
      signal,
    }
  );

  return response.data;
};

// =========================================
// CREATE SCHEDULE
// =========================================

export const createSchedule = async (productionId, scheduleData) => {
  const response = await api.post(
    `/productions/${productionId}/schedules/`,
    {
      name: String(scheduleData?.name || "").trim(),
      planned_days_count: Number(scheduleData?.planned_days_count ?? 7),
      status: scheduleData?.status || "PLANNED",
      notes: String(scheduleData?.notes || "").trim(),
    }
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
  const updatedData = {};

  if (scheduleData?.name !== undefined) {
    updatedData.name = String(scheduleData.name).trim();
  }

  if (scheduleData?.status !== undefined) {
    updatedData.status = scheduleData.status;
  }

  if (scheduleData?.notes !== undefined) {
    updatedData.notes = String(scheduleData.notes || "").trim();
  }

  const response = await api.patch(
    `/productions/${productionId}/schedules/${scheduleId}/`,
    updatedData
  );

  return response.data;
};



// =========================================
// DELETE SCHEDULE
// =========================================

export const deleteSchedule = async (productionId, scheduleId) => {
  await api.delete(
    `/productions/${productionId}/schedules/${scheduleId}/`
  );
};



// =========================================
// ARCHIVE SCHEDULE
// =========================================

// export const archiveSchedule = async (productionId, scheduleId) => {
//   const response = await api.post(
//     `/productions/${productionId}/schedules/${scheduleId}/archive/`
//   );

//   return response.data;
// };

// =========================================
// RESTORE SCHEDULE
// =========================================

// export const restoreSchedule = async (productionId, scheduleId) => {
//   const response = await api.post(
//     `/productions/${productionId}/schedules/${scheduleId}/restore/`
//   );

//   return response.data;
// };