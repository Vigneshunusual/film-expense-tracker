import {
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import {
  addDayDepartment,
  addDayDepartmentSubcategory,
  addExtensionShootingDays,
  addSubcategoryCustomField,
  applyExtensionImpact,
  bulkRepeatEstimateItem,
  createEstimateItem,
  createPeriodCost,
  createProductionCustomSubcategory,
  createSchedule,
  createScheduleCustomDepartment,
  createSharedCost,
  deleteDayDepartmentSubcategory,
  deleteEstimateItem,
  deletePeriodCost,
  deleteSchedule,
  deleteSharedCost,
  deleteShootingDay,
  deleteSubcategoryCustomField,
  extendPeriodCost,
  getDayDepartmentEstimate,
  getPeriodCostDetail,
  getScheduleDetail,
  getScheduleEstimateSummary,
  getScheduleLibrary,
  getShootingDayDetail,
  listAvailableScheduleDepartments,
  listPeriodCosts,
  listProductionCustomSubcategories,
  listProductionSchedules,
  listScheduleRevisions,
  listSharedCosts,
  removeDayDepartment,
  saveDayDepartmentEstimate,
  scheduleKeys,
  updateEstimateItem,
  updatePeriodCost,
  updateSchedule,
  updateSharedCost,
  updateShootingDay,
  updateShootingDayInfo,
  updateSubcategoryCustomField,
} from "../../services/scheduleService";

// =========================================
// SHARED CACHE INVALIDATION
// =========================================

async function invalidateScheduleTotals(
  queryClient,
  productionId,
  scheduleId,
  dayId = null
) {
  const tasks = [
    queryClient.invalidateQueries({
      queryKey: scheduleKeys.list(productionId),
    }),

    queryClient.invalidateQueries({
      queryKey: scheduleKeys.detail(productionId, scheduleId),
    }),

    queryClient.invalidateQueries({
      queryKey: scheduleKeys.estimateSummary(productionId, scheduleId),
    }),

    queryClient.invalidateQueries({
      queryKey: scheduleKeys.revisions(productionId, scheduleId),
    }),

    queryClient.invalidateQueries({
      queryKey: scheduleKeys.periodCosts(productionId, scheduleId),
    }),
  ];

  if (dayId != null) {
    tasks.push(
      queryClient.invalidateQueries({
        queryKey: scheduleKeys.dayDetail(
          productionId,
          scheduleId,
          dayId
        ),
      })
    );
  }

  await Promise.all(tasks);
}

// =========================================
// SHARED CACHE INVALIDATION
// SCREEN 4 — DEPARTMENT ESTIMATES
// =========================================

async function invalidateDayDepartmentEstimate(
  queryClient,
  productionId,
  scheduleId,
  dayId,
  dayDeptId
) {
  await queryClient.invalidateQueries({
    queryKey: scheduleKeys.dayDeptEstimate(
      productionId,
      scheduleId,
      dayId,
      dayDeptId
    ),
  });
}

// =========================================
// QUERIES — SCREENS 1–4
// =========================================

// =========================================
// SCHEDULE LIBRARY
// =========================================

export function useScheduleLibrary({ enabled = true } = {}) {
  return useQuery({
    queryKey: scheduleKeys.library(),

    queryFn: ({ signal }) =>
      getScheduleLibrary({ signal }),

    enabled: Boolean(enabled),
  });
}

// =========================================
// AVAILABLE SCHEDULE DEPARTMENTS
// =========================================

export function useAvailableScheduleDepartments(
  productionId,
  {
    search = "",
    enabled = true,
  } = {}
) {
  const pid = Number(productionId);

  return useQuery({
    queryKey: scheduleKeys.availableDepartments(pid, search),

    queryFn: ({ signal }) =>
      listAvailableScheduleDepartments(pid, {
        search,
        signal,
      }),

    enabled:
      Boolean(enabled) &&
      Number.isFinite(pid) &&
      pid > 0,
  });
}

// =========================================
// PRODUCTION CUSTOM SUBCATEGORIES
// =========================================

export function useProductionCustomSubcategories(
  productionId,
  {
    search = "",
    departmentId = null,
    enabled = true,
  } = {}
) {
  const pid = Number(productionId);

  return useQuery({
    queryKey: [
      "schedules",
      "custom-subcategories",
      pid,
      search,
      departmentId,
    ],

    queryFn: ({ signal }) =>
      listProductionCustomSubcategories(pid, {
        search,
        departmentId,
        signal,
      }),

    enabled:
      Boolean(enabled) &&
      Number.isFinite(pid) &&
      pid > 0,
  });
}

// =========================================
// SCHEDULE LIST
// =========================================

export function useScheduleList(productionId) {
  const pid = Number(productionId);

  return useQuery({
    queryKey: scheduleKeys.list(pid),

    queryFn: ({ signal }) =>
      listProductionSchedules(pid, { signal }),

    enabled:
      Number.isFinite(pid) &&
      pid > 0,
  });
}

// =========================================
// SINGLE SCHEDULE DETAIL
// =========================================

export function useScheduleDetail(productionId, scheduleId) {
  const pid = Number(productionId);
  const sid = Number(scheduleId);

  return useQuery({
    queryKey: scheduleKeys.detail(pid, sid),

    queryFn: ({ signal }) =>
      getScheduleDetail(pid, sid, { signal }),

    enabled:
      Number.isFinite(pid) &&
      pid > 0 &&
      Number.isFinite(sid) &&
      sid > 0,
  });
}

// =========================================
// SHOOTING DAY DETAIL
// =========================================

export function useShootingDayDetail(
  productionId,
  scheduleId,
  dayId
) {
  const pid = Number(productionId);
  const sid = Number(scheduleId);
  const did = Number(dayId);

  return useQuery({
    queryKey: scheduleKeys.dayDetail(pid, sid, did),

    queryFn: ({ signal }) =>
      getShootingDayDetail(pid, sid, did, { signal }),

    enabled:
      Number.isFinite(pid) &&
      pid > 0 &&
      Number.isFinite(sid) &&
      sid > 0 &&
      Number.isFinite(did) &&
      did > 0,
  });
}

// =========================================
// DAY DEPARTMENT ESTIMATE
// =========================================

export function useDayDepartmentEstimate(
  productionId,
  scheduleId,
  dayId,
  dayDeptId,
  { enabled = true } = {}
) {
  const pid = Number(productionId);
  const sid = Number(scheduleId);
  const did = Number(dayId);
  const ddid = Number(dayDeptId);

  return useQuery({
    queryKey: scheduleKeys.dayDeptEstimate(
      pid,
      sid,
      did,
      ddid
    ),

    queryFn: ({ signal }) =>
      getDayDepartmentEstimate(
        pid,
        sid,
        did,
        ddid,
        { signal }
      ),

    enabled:
      Boolean(enabled) &&
      Number.isFinite(pid) &&
      pid > 0 &&
      Number.isFinite(sid) &&
      sid > 0 &&
      Number.isFinite(did) &&
      did > 0 &&
      Number.isFinite(ddid) &&
      ddid > 0,
  });
}

// =========================================
// SHARED COST LIST
// =========================================

export function useSharedCosts(
  productionId,
  scheduleId,
  { enabled = true } = {}
) {
  const pid = Number(productionId);
  const sid = Number(scheduleId);

  return useQuery({
    queryKey: scheduleKeys.sharedCosts(pid, sid),

    queryFn: ({ signal }) =>
      listSharedCosts(pid, sid, { signal }),

    enabled:
      Boolean(enabled) &&
      Number.isFinite(pid) &&
      pid > 0 &&
      Number.isFinite(sid) &&
      sid > 0,
  });
}

// =========================================
// SCHEDULE ESTIMATE SUMMARY
// =========================================

export function useScheduleEstimateSummary(
  productionId,
  scheduleId,
  { enabled = true } = {}
) {
  const pid = Number(productionId);
  const sid = Number(scheduleId);

  return useQuery({
    queryKey: scheduleKeys.estimateSummary(pid, sid),

    queryFn: ({ signal }) =>
      getScheduleEstimateSummary(pid, sid, { signal }),

    enabled:
      Boolean(enabled) &&
      Number.isFinite(pid) &&
      pid > 0 &&
      Number.isFinite(sid) &&
      sid > 0,
  });
}

// =========================================
// SCHEDULE REVISIONS
// =========================================

export function useScheduleRevisions(
  productionId,
  scheduleId,
  {
    shootingDayId,
    dayDepartmentId,
    estimateItemId,
    periodCostId,
    enabled = true,
  } = {}
) {
  const pid = Number(productionId);
  const sid = Number(scheduleId);

  const filters = {
    shootingDayId:
      shootingDayId != null
        ? Number(shootingDayId)
        : undefined,

    dayDepartmentId:
      dayDepartmentId != null
        ? Number(dayDepartmentId)
        : undefined,

    estimateItemId:
      estimateItemId != null
        ? Number(estimateItemId)
        : undefined,

    periodCostId:
      periodCostId != null
        ? Number(periodCostId)
        : undefined,
  };

  return useQuery({
    queryKey: scheduleKeys.revisions(pid, sid, filters),

    queryFn: ({ signal }) =>
      listScheduleRevisions(pid, sid, {
        ...filters,
        signal,
      }),

    enabled:
      Boolean(enabled) &&
      Number.isFinite(pid) &&
      pid > 0 &&
      Number.isFinite(sid) &&
      sid > 0,
  });
}

// =========================================
// MUTATIONS — SCHEDULE & SHOOTING DAY
// =========================================

// =========================================
// CREATE SCHEDULE
// =========================================

export function useCreateSchedule(productionId) {
  const queryClient = useQueryClient();
  const pid = Number(productionId);

  return useMutation({
    mutationFn: (payload) =>
      createSchedule(pid, payload),

    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: scheduleKeys.list(pid),
      });
    },
  });
}

// =========================================
// UPDATE SCHEDULE
// =========================================

export function useUpdateSchedule(productionId) {
  const queryClient = useQueryClient();
  const pid = Number(productionId);

  return useMutation({
    mutationFn: ({ scheduleId, payload }) =>
      updateSchedule(pid, Number(scheduleId), payload),

    onSuccess: async (_data, variables) => {
      await invalidateScheduleTotals(
        queryClient,
        pid,
        Number(variables.scheduleId)
      );
    },
  });
}

// =========================================
// DELETE SCHEDULE
// =========================================

export function useDeleteSchedule(productionId) {
  const queryClient = useQueryClient();
  const pid = Number(productionId);

  return useMutation({
    mutationFn: (scheduleId) =>
      deleteSchedule(pid, Number(scheduleId)),

    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: scheduleKeys.list(pid),
      });
    },
  });
}

// =========================================
// ADD EXTENSION SHOOTING DAYS
// =========================================

export function useAddExtensionDays(
  productionId,
  scheduleId
) {
  const queryClient = useQueryClient();
  const pid = Number(productionId);
  const sid = Number(scheduleId);

  return useMutation({
    mutationFn: (payload) =>
      addExtensionShootingDays(pid, sid, payload),

    onSuccess: async () => {
      await invalidateScheduleTotals(
        queryClient,
        pid,
        sid
      );
    },
  });
}

// =========================================
// UPDATE SHOOTING DAY
// =========================================

export function useUpdateShootingDay(
  productionId,
  scheduleId
) {
  const queryClient = useQueryClient();
  const pid = Number(productionId);
  const sid = Number(scheduleId);

  return useMutation({
    mutationFn: ({ dayId, payload }) =>
      updateShootingDay(
        pid,
        sid,
        Number(dayId),
        payload
      ),

    onSuccess: async (_data, variables) => {
      await invalidateScheduleTotals(
        queryClient,
        pid,
        sid,
        Number(variables.dayId)
      );
    },
  });
}

// =========================================
// DELETE SHOOTING DAY
// SCREEN 2 — RETAINED
// =========================================

export function useDeleteShootingDay(
  productionId,
  scheduleId
) {
  const queryClient = useQueryClient();
  const pid = Number(productionId);
  const sid = Number(scheduleId);

  return useMutation({
    mutationFn: (dayId) =>
      deleteShootingDay(pid, sid, Number(dayId)),

    onSuccess: async () => {
      await invalidateScheduleTotals(
        queryClient,
        pid,
        sid
      );
    },
  });
}

// =========================================
// UPDATE SHOOTING DAY INFORMATION
// =========================================

export function useUpdateShootingDayInfo(
  productionId,
  scheduleId,
  dayId
) {
  const queryClient = useQueryClient();
  const pid = Number(productionId);
  const sid = Number(scheduleId);
  const did = Number(dayId);

  return useMutation({
    mutationFn: (payload) =>
      updateShootingDayInfo(
        pid,
        sid,
        did,
        payload
      ),

    onSuccess: async () => {
      await invalidateScheduleTotals(
        queryClient,
        pid,
        sid,
        did
      );
    },
  });
}

// =========================================
// MUTATIONS — SCREEN 4 DEPARTMENT MANAGEMENT
// =========================================

// =========================================
// CREATE CUSTOM DEPARTMENT
// =========================================

export function useCreateScheduleCustomDepartment(
  productionId
) {
  const queryClient = useQueryClient();
  const pid = Number(productionId);

  return useMutation({
    mutationFn: (payload) =>
      createScheduleCustomDepartment(pid, payload),

    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: scheduleKeys.availableDepartments(pid),
      });
    },
  });
}

// =========================================
// ADD DEPARTMENT TO SHOOTING DAY
// =========================================

export function useAddDayDepartment(
  productionId,
  scheduleId,
  dayId
) {
  const queryClient = useQueryClient();
  const pid = Number(productionId);
  const sid = Number(scheduleId);
  const did = Number(dayId);

  return useMutation({
    mutationFn: (payload) =>
      addDayDepartment(pid, sid, did, payload),

    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: scheduleKeys.availableDepartments(pid),
        }),

        invalidateScheduleTotals(
          queryClient,
          pid,
          sid,
          did
        ),
      ]);
    },
  });
}

// =========================================
// REMOVE DEPARTMENT FROM SHOOTING DAY
// =========================================

export function useRemoveDayDepartment(
  productionId,
  scheduleId,
  dayId
) {
  const queryClient = useQueryClient();
  const pid = Number(productionId);
  const sid = Number(scheduleId);
  const did = Number(dayId);

  return useMutation({
    mutationFn: (dayDeptId) =>
      removeDayDepartment(
        pid,
        sid,
        did,
        Number(dayDeptId)
      ),

    onSuccess: async (_data, dayDeptId) => {
      queryClient.removeQueries({
        queryKey: scheduleKeys.dayDeptEstimate(
          pid,
          sid,
          did,
          Number(dayDeptId)
        ),
      });

      await invalidateScheduleTotals(
        queryClient,
        pid,
        sid,
        did
      );
    },
  });
}

// =========================================
// SAVE DAY DEPARTMENT ESTIMATE
// =========================================

export function useSaveDayDepartmentEstimate(
  productionId,
  scheduleId,
  dayId
) {
  const queryClient = useQueryClient();
  const pid = Number(productionId);
  const sid = Number(scheduleId);
  const did = Number(dayId);

  return useMutation({
    mutationFn: ({ dayDeptId, payload }) =>
      saveDayDepartmentEstimate(
        pid,
        sid,
        did,
        Number(dayDeptId),
        payload
      ),

    onSuccess: async (updatedEstimate, variables) => {
      queryClient.setQueryData(
        scheduleKeys.dayDeptEstimate(
          pid,
          sid,
          did,
          Number(variables.dayDeptId)
        ),
        updatedEstimate
      );

      await invalidateScheduleTotals(
        queryClient,
        pid,
        sid,
        did
      );
    },
  });
}

// =========================================
// ADD DEPARTMENT SUBCATEGORY
// =========================================

export function useAddDayDepartmentSubcategory(
  productionId,
  scheduleId,
  dayId
) {
  const queryClient = useQueryClient();
  const pid = Number(productionId);
  const sid = Number(scheduleId);
  const did = Number(dayId);

  return useMutation({
    mutationFn: ({ dayDeptId, payload }) =>
      addDayDepartmentSubcategory(
        pid,
        sid,
        did,
        Number(dayDeptId),
        payload
      ),

    onSuccess: async (_data, variables) => {
      await Promise.all([
        invalidateDayDepartmentEstimate(
          queryClient,
          pid,
          sid,
          did,
          Number(variables.dayDeptId)
        ),

        queryClient.invalidateQueries({
          queryKey: scheduleKeys.dayDetail(
            pid,
            sid,
            did
          ),
        }),
      ]);
    },
  });
}

// =========================================
// CREATE PRODUCTION CUSTOM SUBCATEGORY
// =========================================

export function useCreateProductionCustomSubcategory(
  productionId
) {
  const queryClient = useQueryClient();
  const pid = Number(productionId);

  return useMutation({
    mutationFn: (payload) =>
      createProductionCustomSubcategory(pid, payload),

    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: [
          "schedules",
          "custom-subcategories",
          pid,
        ],
      });
    },
  });
}

// =========================================
// DELETE DEPARTMENT SUBCATEGORY
// =========================================

export function useDeleteDayDepartmentSubcategory(
  productionId,
  scheduleId,
  dayId
) {
  const queryClient = useQueryClient();
  const pid = Number(productionId);
  const sid = Number(scheduleId);
  const did = Number(dayId);

  return useMutation({
    mutationFn: ({ dayDeptId, subcategoryId }) =>
      deleteDayDepartmentSubcategory(
        pid,
        sid,
        did,
        Number(dayDeptId),
        Number(subcategoryId)
      ),

    onSuccess: async (_data, variables) => {
      await Promise.all([
        invalidateDayDepartmentEstimate(
          queryClient,
          pid,
          sid,
          did,
          Number(variables.dayDeptId)
        ),

        invalidateScheduleTotals(
          queryClient,
          pid,
          sid,
          did
        ),
      ]);
    },
  });
}

// =========================================
// SUBCATEGORY CUSTOM FIELDS (+ ADD FIELD)
// =========================================

export function useAddSubcategoryCustomField(
  productionId,
  scheduleId,
  dayId
) {
  const queryClient = useQueryClient();
  const pid = Number(productionId);
  const sid = Number(scheduleId);
  const did = Number(dayId);

  return useMutation({
    mutationFn: ({ dayDeptId, subcategoryId, payload }) =>
      addSubcategoryCustomField(
        pid,
        sid,
        did,
        Number(dayDeptId),
        Number(subcategoryId),
        payload
      ),

    onSuccess: async (updatedEstimate, variables) => {
      queryClient.setQueryData(
        scheduleKeys.dayDeptEstimate(
          pid,
          sid,
          did,
          Number(variables.dayDeptId)
        ),
        updatedEstimate
      );
      await invalidateDayDepartmentEstimate(
        queryClient,
        pid,
        sid,
        did,
        Number(variables.dayDeptId)
      );
    },
  });
}

export function useUpdateSubcategoryCustomField(
  productionId,
  scheduleId,
  dayId
) {
  const queryClient = useQueryClient();
  const pid = Number(productionId);
  const sid = Number(scheduleId);
  const did = Number(dayId);

  return useMutation({
    mutationFn: ({ dayDeptId, subcategoryId, fieldKey, payload }) =>
      updateSubcategoryCustomField(
        pid,
        sid,
        did,
        Number(dayDeptId),
        Number(subcategoryId),
        fieldKey,
        payload
      ),

    onSuccess: async (updatedEstimate, variables) => {
      queryClient.setQueryData(
        scheduleKeys.dayDeptEstimate(
          pid,
          sid,
          did,
          Number(variables.dayDeptId)
        ),
        updatedEstimate
      );
      await invalidateScheduleTotals(queryClient, pid, sid, did);
    },
  });
}

export function useDeleteSubcategoryCustomField(
  productionId,
  scheduleId,
  dayId
) {
  const queryClient = useQueryClient();
  const pid = Number(productionId);
  const sid = Number(scheduleId);
  const did = Number(dayId);

  return useMutation({
    mutationFn: ({ dayDeptId, subcategoryId, fieldKey }) =>
      deleteSubcategoryCustomField(
        pid,
        sid,
        did,
        Number(dayDeptId),
        Number(subcategoryId),
        fieldKey
      ),

    onSuccess: async (updatedEstimate, variables) => {
      queryClient.setQueryData(
        scheduleKeys.dayDeptEstimate(
          pid,
          sid,
          did,
          Number(variables.dayDeptId)
        ),
        updatedEstimate
      );
      await invalidateScheduleTotals(queryClient, pid, sid, did);
    },
  });
}

// =========================================
// CREATE ESTIMATE ITEM
// =========================================

export function useCreateEstimateItem(
  productionId,
  scheduleId,
  dayId
) {
  const queryClient = useQueryClient();
  const pid = Number(productionId);
  const sid = Number(scheduleId);
  const did = Number(dayId);

  return useMutation({
    mutationFn: ({
      dayDeptId,
      subcategoryId,
      payload,
    }) =>
      createEstimateItem(
        pid,
        sid,
        did,
        Number(dayDeptId),
        Number(subcategoryId),
        payload
      ),

    onSuccess: async (updatedEstimate, variables) => {
      queryClient.setQueryData(
        scheduleKeys.dayDeptEstimate(
          pid,
          sid,
          did,
          Number(variables.dayDeptId)
        ),
        updatedEstimate
      );

      await invalidateScheduleTotals(
        queryClient,
        pid,
        sid,
        did
      );
    },
  });
}

// =========================================
// UPDATE ESTIMATE ITEM
// =========================================

export function useUpdateEstimateItem(
  productionId,
  scheduleId,
  dayId
) {
  const queryClient = useQueryClient();
  const pid = Number(productionId);
  const sid = Number(scheduleId);
  const did = Number(dayId);

  return useMutation({
    mutationFn: ({
      dayDeptId,
      itemId,
      payload,
    }) =>
      updateEstimateItem(
        pid,
        sid,
        did,
        Number(dayDeptId),
        Number(itemId),
        payload
      ),

    onSuccess: async (updatedEstimate, variables) => {
      queryClient.setQueryData(
        scheduleKeys.dayDeptEstimate(
          pid,
          sid,
          did,
          Number(variables.dayDeptId)
        ),
        updatedEstimate
      );

      await invalidateScheduleTotals(
        queryClient,
        pid,
        sid,
        did
      );
    },
  });
}

// =========================================
// DELETE ESTIMATE ITEM
// =========================================

export function useDeleteEstimateItem(
  productionId,
  scheduleId,
  dayId
) {
  const queryClient = useQueryClient();
  const pid = Number(productionId);
  const sid = Number(scheduleId);
  const did = Number(dayId);

  return useMutation({
    mutationFn: ({ dayDeptId, itemId }) =>
      deleteEstimateItem(
        pid,
        sid,
        did,
        Number(dayDeptId),
        Number(itemId)
      ),

    onSuccess: async (updatedEstimate, variables) => {
      if (updatedEstimate) {
        queryClient.setQueryData(
          scheduleKeys.dayDeptEstimate(
            pid,
            sid,
            did,
            Number(variables.dayDeptId)
          ),
          updatedEstimate
        );
      }

      await invalidateScheduleTotals(
        queryClient,
        pid,
        sid,
        did
      );

      await invalidateDayDepartmentEstimate(
        queryClient,
        pid,
        sid,
        did,
        Number(variables.dayDeptId)
      );
    },
  });
}

// =========================================
// MUTATIONS — SHARED COSTS
// =========================================

// =========================================
// CREATE SHARED COST
// =========================================

export function useCreateSharedCost(
  productionId,
  scheduleId,
  dayId
) {
  const queryClient = useQueryClient();
  const pid = Number(productionId);
  const sid = Number(scheduleId);
  const did = Number(dayId);

  return useMutation({
    mutationFn: (payload) =>
      createSharedCost(pid, sid, payload),

    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: scheduleKeys.sharedCosts(pid, sid),
        }),

        queryClient.invalidateQueries({
          queryKey: [
            "schedules",
            "day-department-estimate",
            pid,
            sid,
          ],
        }),

        invalidateScheduleTotals(
          queryClient,
          pid,
          sid,
          did
        ),
      ]);
    },
  });
}

// =========================================
// UPDATE SHARED COST
// =========================================

export function useUpdateSharedCost(
  productionId,
  scheduleId,
  dayId
) {
  const queryClient = useQueryClient();
  const pid = Number(productionId);
  const sid = Number(scheduleId);
  const did = Number(dayId);

  return useMutation({
    mutationFn: ({ sharedCostId, payload }) =>
      updateSharedCost(
        pid,
        sid,
        Number(sharedCostId),
        payload
      ),

    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: scheduleKeys.sharedCosts(pid, sid),
        }),

        queryClient.invalidateQueries({
          queryKey: [
            "schedules",
            "day-department-estimate",
            pid,
            sid,
          ],
        }),

        invalidateScheduleTotals(
          queryClient,
          pid,
          sid,
          did
        ),
      ]);
    },
  });
}

// =========================================
// DELETE SHARED COST
// =========================================

export function useDeleteSharedCost(
  productionId,
  scheduleId,
  dayId
) {
  const queryClient = useQueryClient();
  const pid = Number(productionId);
  const sid = Number(scheduleId);
  const did = Number(dayId);

  return useMutation({
    mutationFn: (sharedCostId) =>
      deleteSharedCost(
        pid,
        sid,
        Number(sharedCostId)
      ),

    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: scheduleKeys.sharedCosts(pid, sid),
        }),

        queryClient.invalidateQueries({
          queryKey: [
            "schedules",
            "day-department-estimate",
            pid,
            sid,
          ],
        }),

        invalidateScheduleTotals(
          queryClient,
          pid,
          sid,
          did
        ),
      ]);
    },
  });
}

// =========================================
// BULK REPEAT ESTIMATE ITEM (WORKFLOW A & B)
// =========================================

export function useBulkRepeatEstimateItem(
  productionId,
  scheduleId,
  dayId = null
) {
  const queryClient = useQueryClient();
  const pid = Number(productionId);
  const sid = Number(scheduleId);
  const did = dayId != null ? Number(dayId) : null;

  return useMutation({
    mutationFn: (payload) =>
      bulkRepeatEstimateItem(pid, sid, payload),

    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: ["schedules", "day-detail", pid, sid],
        }),

        queryClient.invalidateQueries({
          queryKey: [
            "schedules",
            "day-department-estimate",
            pid,
            sid,
          ],
        }),

        invalidateScheduleTotals(
          queryClient,
          pid,
          sid,
          did
        ),
      ]);
    },
  });
}

// =========================================
// PRODUCTION PERIOD & ONE-TIME COSTS
// =========================================

export function usePeriodCosts(
  productionId,
  scheduleId,
  { enabled = true } = {}
) {
  const pid = Number(productionId);
  const sid = Number(scheduleId);

  return useQuery({
    queryKey: scheduleKeys.periodCosts(pid, sid),

    queryFn: ({ signal }) =>
      listPeriodCosts(pid, sid, { signal }),

    enabled:
      Boolean(enabled) &&
      Number.isFinite(pid) &&
      pid > 0 &&
      Number.isFinite(sid) &&
      sid > 0,
  });
}

export function usePeriodCostDetail(
  productionId,
  scheduleId,
  periodCostId,
  { enabled = true } = {}
) {
  const pid = Number(productionId);
  const sid = Number(scheduleId);
  const pcId = Number(periodCostId);

  return useQuery({
    queryKey: scheduleKeys.periodCostDetail(pid, sid, pcId),

    queryFn: ({ signal }) =>
      getPeriodCostDetail(pid, sid, pcId, { signal }),

    enabled:
      Boolean(enabled) &&
      Number.isFinite(pid) &&
      pid > 0 &&
      Number.isFinite(sid) &&
      sid > 0 &&
      Number.isFinite(pcId) &&
      pcId > 0,
  });
}

export function useCreatePeriodCost(
  productionId,
  scheduleId,
  dayId = null
) {
  const queryClient = useQueryClient();
  const pid = Number(productionId);
  const sid = Number(scheduleId);
  const did = dayId != null ? Number(dayId) : null;

  return useMutation({
    mutationFn: (payload) =>
      createPeriodCost(pid, sid, payload),

    onSuccess: async () => {
      await invalidateScheduleTotals(
        queryClient,
        pid,
        sid,
        did
      );
    },
  });
}

export function useUpdatePeriodCost(
  productionId,
  scheduleId,
  dayId = null
) {
  const queryClient = useQueryClient();
  const pid = Number(productionId);
  const sid = Number(scheduleId);
  const did = dayId != null ? Number(dayId) : null;

  return useMutation({
    mutationFn: ({ periodCostId, payload }) =>
      updatePeriodCost(
        pid,
        sid,
        Number(periodCostId),
        payload
      ),

    onSuccess: async (_, variables) => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: scheduleKeys.periodCostDetail(
            pid,
            sid,
            Number(variables.periodCostId)
          ),
        }),

        invalidateScheduleTotals(
          queryClient,
          pid,
          sid,
          did
        ),
      ]);
    },
  });
}

export function useDeletePeriodCost(
  productionId,
  scheduleId,
  dayId = null
) {
  const queryClient = useQueryClient();
  const pid = Number(productionId);
  const sid = Number(scheduleId);
  const did = dayId != null ? Number(dayId) : null;

  return useMutation({
    mutationFn: ({ periodCostId, reason = "" }) =>
      deletePeriodCost(
        pid,
        sid,
        Number(periodCostId),
        { reason }
      ),

    onSuccess: async (_, variables) => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: scheduleKeys.periodCostDetail(
            pid,
            sid,
            Number(variables.periodCostId)
          ),
        }),

        invalidateScheduleTotals(
          queryClient,
          pid,
          sid,
          did
        ),
      ]);
    },
  });
}

export function useExtendPeriodCost(
  productionId,
  scheduleId,
  dayId = null
) {
  const queryClient = useQueryClient();
  const pid = Number(productionId);
  const sid = Number(scheduleId);
  const did = dayId != null ? Number(dayId) : null;

  return useMutation({
    mutationFn: ({ periodCostId, payload }) =>
      extendPeriodCost(
        pid,
        sid,
        Number(periodCostId),
        payload
      ),

    onSuccess: async (_, variables) => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: scheduleKeys.periodCostDetail(
            pid,
            sid,
            Number(variables.periodCostId)
          ),
        }),

        invalidateScheduleTotals(
          queryClient,
          pid,
          sid,
          did
        ),
      ]);
    },
  });
}

export function useApplyExtensionImpact(
  productionId,
  scheduleId,
  dayId = null
) {
  const queryClient = useQueryClient();
  const pid = Number(productionId);
  const sid = Number(scheduleId);
  const did = dayId != null ? Number(dayId) : null;

  return useMutation({
    mutationFn: (payload) =>
      applyExtensionImpact(pid, sid, payload),

    onSuccess: async () => {
      await invalidateScheduleTotals(
        queryClient,
        pid,
        sid,
        did
      );
    },
  });
}