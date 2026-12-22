
// - scheduleService.js = knows how to communicate with the backend.
// - useSchedules.js = manages when to fetch, create, update or delete data.
// - ScheduleDashboard.jsx = displays the data to the user.



import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  createSchedule,
  deleteSchedule,
  listProductionSchedules,
  scheduleKeys,
  updateSchedule,
} from "../../services/scheduleService";

// =========================================
// GET ALL SCHEDULES FOR A PRODUCTION
// =========================================

export function useScheduleList(productionId) {
  return useQuery({
    queryKey: scheduleKeys.list(productionId),
    queryFn: ({ signal }) =>
      listProductionSchedules(productionId, { signal }),
    enabled: Boolean(productionId),
  });
}

// =========================================
// CREATE SCHEDULE
// =========================================

export function useCreateSchedule(productionId) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload) => createSchedule(productionId, payload),

    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ["schedules", "list", Number(productionId)],
      });
    },
  });
}

// =========================================
// UPDATE SCHEDULE
// =========================================

export function useUpdateSchedule(productionId) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ scheduleId, payload }) =>
      updateSchedule(productionId, scheduleId, payload),

    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({
        queryKey: ["schedules", "list", Number(productionId)],
      });

      if (variables?.scheduleId) {
        queryClient.invalidateQueries({
          queryKey: scheduleKeys.detail(
            productionId,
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

  return useMutation({
    mutationFn: (scheduleId) =>
      deleteSchedule(productionId, scheduleId),

    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ["schedules", "list", Number(productionId)],
      });
    },
  });
}