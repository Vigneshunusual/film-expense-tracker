import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  addExtensionShootingDays,
  createSchedule,
  deleteSchedule,
  deleteShootingDay,
  getScheduleDetail,
  getScheduleEstimateSummary,
  listProductionSchedules,
  scheduleKeys,
  updateSchedule,
  updateShootingDay,
} from "../../services/scheduleService";

// =========================================
// GET ALL SCHEDULES FOR A PRODUCTION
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
// GET SCHEDULE ESTIMATE-ONLY SUMMARY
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
// CREATE SCHEDULE
// =========================================

export function useCreateSchedule(productionId) {
  const queryClient = useQueryClient();
  const normalizedProductionId = Number(productionId);

  return useMutation({
    mutationFn: (payload) =>
      createSchedule(normalizedProductionId, payload),

    onSuccess: () => {
      queryClient.invalidateQueries({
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
        scheduleId,
        payload
      ),

    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({
        queryKey: scheduleKeys.list(normalizedProductionId),
      });

      if (variables?.scheduleId) {
        queryClient.invalidateQueries({
          queryKey: scheduleKeys.detail(
            normalizedProductionId,
            variables.scheduleId
          ),
        });

        queryClient.invalidateQueries({
          queryKey: scheduleKeys.estimateSummary(
            normalizedProductionId,
            variables.scheduleId
          ),
        });
      }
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
      deleteSchedule(normalizedProductionId, scheduleId),

    onSuccess: () => {
      queryClient.invalidateQueries({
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

  return useMutation({
    mutationFn: ({
      count,
      copyStructureFromDayId = null,
    }) =>
      addExtensionShootingDays(
        normalizedProductionId,
        scheduleId,
        count,
        copyStructureFromDayId
      ),

    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: scheduleKeys.list(normalizedProductionId),
      });

      queryClient.invalidateQueries({
        queryKey: scheduleKeys.detail(
          normalizedProductionId,
          scheduleId
        ),
      });

      queryClient.invalidateQueries({
        queryKey: scheduleKeys.estimateSummary(
          normalizedProductionId,
          scheduleId
        ),
      });
    },
  });
}

// =========================================
// UPDATE SHOOTING DAY
// =========================================

export function useUpdateShootingDay(productionId, scheduleId) {
  const queryClient = useQueryClient();
  const normalizedProductionId = Number(productionId);

  return useMutation({
    mutationFn: ({ dayId, payload }) =>
      updateShootingDay(
        normalizedProductionId,
        scheduleId,
        dayId,
        payload
      ),

    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({
        queryKey: scheduleKeys.list(normalizedProductionId),
      });

      queryClient.invalidateQueries({
        queryKey: scheduleKeys.detail(
          normalizedProductionId,
          scheduleId
        ),
      });

      queryClient.invalidateQueries({
        queryKey: scheduleKeys.estimateSummary(
          normalizedProductionId,
          scheduleId
        ),
      });

      if (variables?.dayId) {
        queryClient.invalidateQueries({
          queryKey: scheduleKeys.dayDetail(
            normalizedProductionId,
            scheduleId,
            variables.dayId
          ),
        });
      }
    },
  });
}

// =========================================
// DELETE SHOOTING DAY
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
        dayId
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