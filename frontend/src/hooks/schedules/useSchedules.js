import {
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import {
  addExtensionShootingDays,
  createSchedule,
  deleteSchedule,
  deleteShootingDay,
  getScheduleDetail,
  getScheduleEstimateSummary,
  getShootingDayDetail,
  listProductionSchedules,
  listScheduleRevisions,
  scheduleKeys,
  updateSchedule,
  updateShootingDay,
  updateShootingDayInfo,
} from "../../services/scheduleService";

// =========================================
// GET ALL SCHEDULES
// =========================================

export function useScheduleList(productionId) {
  const normalizedProductionId = Number(productionId);

  return useQuery({
    queryKey: scheduleKeys.list(normalizedProductionId),

    queryFn: ({ signal }) =>
      listProductionSchedules(normalizedProductionId, { signal }),

    enabled:
      Number.isFinite(normalizedProductionId) &&
      normalizedProductionId > 0,
  });
}

// =========================================
// GET SCHEDULE DETAIL
// =========================================

export function useScheduleDetail(productionId, scheduleId) {
  const normalizedProductionId = Number(productionId);
  const normalizedScheduleId = Number(scheduleId);

  return useQuery({
    queryKey: scheduleKeys.detail(
      normalizedProductionId,
      normalizedScheduleId
    ),

    queryFn: ({ signal }) =>
      getScheduleDetail(
        normalizedProductionId,
        normalizedScheduleId,
        { signal }
      ),

    enabled:
      Number.isFinite(normalizedProductionId) &&
      normalizedProductionId > 0 &&
      Number.isFinite(normalizedScheduleId) &&
      normalizedScheduleId > 0,
  });
}

// =========================================
// GET SHOOTING DAY DETAIL
// SCREEN 3
// =========================================

export function useShootingDayDetail(
  productionId,
  scheduleId,
  dayId
) {
  const normalizedProductionId = Number(productionId);
  const normalizedScheduleId = Number(scheduleId);
  const normalizedDayId = Number(dayId);

  return useQuery({
    queryKey: scheduleKeys.dayDetail(
      normalizedProductionId,
      normalizedScheduleId,
      normalizedDayId
    ),

    queryFn: ({ signal }) =>
      getShootingDayDetail(
        normalizedProductionId,
        normalizedScheduleId,
        normalizedDayId,
        { signal }
      ),

    enabled:
      Number.isFinite(normalizedProductionId) &&
      normalizedProductionId > 0 &&
      Number.isFinite(normalizedScheduleId) &&
      normalizedScheduleId > 0 &&
      Number.isFinite(normalizedDayId) &&
      normalizedDayId > 0,
  });
}

// =========================================
// GET SCHEDULE ESTIMATE SUMMARY
// =========================================

export function useScheduleEstimateSummary(
  productionId,
  scheduleId,
  { enabled = true } = {}
) {
  const normalizedProductionId = Number(productionId);
  const normalizedScheduleId = Number(scheduleId);

  return useQuery({
    queryKey: scheduleKeys.estimateSummary(
      normalizedProductionId,
      normalizedScheduleId
    ),

    queryFn: ({ signal }) =>
      getScheduleEstimateSummary(
        normalizedProductionId,
        normalizedScheduleId,
        { signal }
      ),

    enabled:
      Boolean(enabled) &&
      Number.isFinite(normalizedProductionId) &&
      normalizedProductionId > 0 &&
      Number.isFinite(normalizedScheduleId) &&
      normalizedScheduleId > 0,
  });
}

// =========================================
// LIST SCHEDULE ESTIMATE REVISIONS
// SCREEN 3
// =========================================

export function useScheduleRevisions(
  productionId,
  scheduleId,
  {
    shootingDayId,
    dayDepartmentId,
    estimateItemId,
    enabled = true,
  } = {}
) {
  const normalizedProductionId = Number(productionId);
  const normalizedScheduleId = Number(scheduleId);

  const filters = {
    shootingDayId:
      shootingDayId != null ? Number(shootingDayId) : undefined,

    dayDepartmentId:
      dayDepartmentId != null ? Number(dayDepartmentId) : undefined,

    estimateItemId:
      estimateItemId != null ? Number(estimateItemId) : undefined,
  };

  return useQuery({
    queryKey: scheduleKeys.revisions(
      normalizedProductionId,
      normalizedScheduleId,
      filters
    ),

    queryFn: ({ signal }) =>
      listScheduleRevisions(
        normalizedProductionId,
        normalizedScheduleId,
        { ...filters, signal }
      ),

    enabled:
      Boolean(enabled) &&
      Number.isFinite(normalizedProductionId) &&
      normalizedProductionId > 0 &&
      Number.isFinite(normalizedScheduleId) &&
      normalizedScheduleId > 0,
  });
}

// =========================================
// CREATE SCHEDULE
// =========================================

export function useCreateSchedule(productionId) {
  const queryClient = useQueryClient();
  const normalizedProductionId = Number(productionId);

  return useMutation({
    mutationFn: (payload) =>
      createSchedule(normalizedProductionId, payload),

    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: scheduleKeys.list(normalizedProductionId),
      });
    },
  });
}

// =========================================
// UPDATE SCHEDULE
// =========================================

export function useUpdateSchedule(productionId) {
  const queryClient = useQueryClient();
  const normalizedProductionId = Number(productionId);

  return useMutation({
    mutationFn: ({ scheduleId, payload }) =>
      updateSchedule(
        normalizedProductionId,
        Number(scheduleId),
        payload
      ),

    onSuccess: async (_data, variables) => {
      const normalizedScheduleId = Number(variables.scheduleId);

      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: scheduleKeys.list(normalizedProductionId),
        }),

        queryClient.invalidateQueries({
          queryKey: scheduleKeys.detail(
            normalizedProductionId,
            normalizedScheduleId
          ),
        }),

        queryClient.invalidateQueries({
          queryKey: scheduleKeys.estimateSummary(
            normalizedProductionId,
            normalizedScheduleId
          ),
        }),
      ]);
    },
  });
}

// =========================================
// DELETE SCHEDULE
// =========================================

export function useDeleteSchedule(productionId) {
  const queryClient = useQueryClient();
  const normalizedProductionId = Number(productionId);

  return useMutation({
    mutationFn: (scheduleId) =>
      deleteSchedule(
        normalizedProductionId,
        Number(scheduleId)
      ),

    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: scheduleKeys.list(normalizedProductionId),
      });
    },
  });
}

// =========================================
// ADD EXTENSION SHOOTING DAYS
// =========================================

export function useAddExtensionDays(productionId, scheduleId) {
  const queryClient = useQueryClient();

  const normalizedProductionId = Number(productionId);
  const normalizedScheduleId = Number(scheduleId);

  return useMutation({
    mutationFn: (payload) =>
      addExtensionShootingDays(
        normalizedProductionId,
        normalizedScheduleId,
        payload
      ),

    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: scheduleKeys.list(normalizedProductionId),
        }),

        queryClient.invalidateQueries({
          queryKey: scheduleKeys.detail(
            normalizedProductionId,
            normalizedScheduleId
          ),
        }),

        queryClient.invalidateQueries({
          queryKey: scheduleKeys.estimateSummary(
            normalizedProductionId,
            normalizedScheduleId
          ),
        }),
      ]);
    },
  });
}

// =========================================
// UPDATE SHOOTING DAY
// SCREEN 2
// =========================================

export function useUpdateShootingDay(productionId, scheduleId) {
  const queryClient = useQueryClient();

  const normalizedProductionId = Number(productionId);
  const normalizedScheduleId = Number(scheduleId);

  return useMutation({
    mutationFn: ({ dayId, payload }) =>
      updateShootingDay(
        normalizedProductionId,
        normalizedScheduleId,
        Number(dayId),
        payload
      ),

    onSuccess: async (_data, variables) => {
      const normalizedDayId = Number(variables.dayId);

      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: scheduleKeys.list(normalizedProductionId),
        }),

        queryClient.invalidateQueries({
          queryKey: scheduleKeys.detail(
            normalizedProductionId,
            normalizedScheduleId
          ),
        }),

        queryClient.invalidateQueries({
          queryKey: scheduleKeys.estimateSummary(
            normalizedProductionId,
            normalizedScheduleId
          ),
        }),

        queryClient.invalidateQueries({
          queryKey: scheduleKeys.dayDetail(
            normalizedProductionId,
            normalizedScheduleId,
            normalizedDayId
          ),
        }),
      ]);
    },
  });
}

// =========================================
// DELETE SHOOTING DAY
// SCREEN 2 — RETAINED
// =========================================

export function useDeleteShootingDay(productionId, scheduleId) {
  const queryClient = useQueryClient();

  const normalizedProductionId = Number(productionId);
  const normalizedScheduleId = Number(scheduleId);

  return useMutation({
    mutationFn: (dayId) =>
      deleteShootingDay(
        normalizedProductionId,
        normalizedScheduleId,
        Number(dayId)
      ),

    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: scheduleKeys.list(normalizedProductionId),
        }),

        queryClient.invalidateQueries({
          queryKey: scheduleKeys.detail(
            normalizedProductionId,
            normalizedScheduleId
          ),
        }),

        queryClient.invalidateQueries({
          queryKey: scheduleKeys.estimateSummary(
            normalizedProductionId,
            normalizedScheduleId
          ),
        }),
      ]);
    },
  });
}

// =========================================
// UPDATE OPTIONAL SHOOTING INFORMATION
// SCREEN 3
// =========================================

export function useUpdateShootingDayInfo(
  productionId,
  scheduleId,
  dayId
) {
  const queryClient = useQueryClient();

  const normalizedProductionId = Number(productionId);
  const normalizedScheduleId = Number(scheduleId);
  const normalizedDayId = Number(dayId);

  return useMutation({
    mutationFn: (payload) =>
      updateShootingDayInfo(
        normalizedProductionId,
        normalizedScheduleId,
        normalizedDayId,
        payload
      ),

    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: scheduleKeys.dayDetail(
            normalizedProductionId,
            normalizedScheduleId,
            normalizedDayId
          ),
        }),

        queryClient.invalidateQueries({
          queryKey: scheduleKeys.detail(
            normalizedProductionId,
            normalizedScheduleId
          ),
        }),

        queryClient.invalidateQueries({
          queryKey: scheduleKeys.list(normalizedProductionId),
        }),
      ]);
    },
  });
}