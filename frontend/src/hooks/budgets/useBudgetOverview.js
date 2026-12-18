import { useCallback, useEffect, useRef, useState } from "react";

import { getProductionBudgetOverview } from "../../services/budgetService";
import { extractApiErrorMessage } from "../../utils/productionUtils";

export default function useBudgetOverview(
  productionId,
  { onOverviewLoaded } = {}
) {
  const [overview, setOverview] = useState(null);
  const [isLoading, setIsLoading] = useState(Boolean(productionId));
  const [loadError, setLoadError] = useState("");

  const activeProductionIdRef = useRef(productionId);
  const activeRequestControllerRef = useRef(null);
  const onLoadedRef = useRef(onOverviewLoaded);

  useEffect(() => {
    onLoadedRef.current = onOverviewLoaded;
  }, [onOverviewLoaded]);

  const handleSuccess = useCallback(
    (data, controller) => {
      if (
        controller.signal.aborted ||
        activeProductionIdRef.current !== productionId
      ) {
        return;
      }

      if (
        data?.summary?.production_id !== undefined &&
        Number(data.summary.production_id) !== Number(productionId)
      ) {
        return;
      }

      setOverview(data);
      onLoadedRef.current?.(data);
    },
    [productionId]
  );

  const handleError = useCallback(
    (err, controller) => {
      if (
        controller.signal.aborted ||
        err?.code === "ERR_CANCELED" ||
        err?.name === "CanceledError" ||
        activeProductionIdRef.current !== productionId
      ) {
        return;
      }

      setLoadError(
        extractApiErrorMessage(err, "Unable to load production budget.")
      );
    },
    [productionId]
  );

  const handleFinally = useCallback(
    (controller) => {
      if (
        !controller.signal.aborted &&
        activeProductionIdRef.current === productionId
      ) {
        setIsLoading(false);
      }
    },
    [productionId]
  );

  useEffect(() => {
    activeProductionIdRef.current = productionId;
    if (!productionId) {
      return undefined;
    }

    const controller = new AbortController();
    activeRequestControllerRef.current = controller;

    getProductionBudgetOverview(productionId, { signal: controller.signal })
      .then((data) => handleSuccess(data, controller))
      .catch((err) => handleError(err, controller))
      .finally(() => handleFinally(controller));

    return () => {
      activeRequestControllerRef.current?.abort();
      activeRequestControllerRef.current = null;
    };
  }, [productionId, handleSuccess, handleError, handleFinally]);

  const refreshOverview = useCallback(
    ({ silent = false } = {}) => {
      if (!productionId) {
        return Promise.resolve(null);
      }

      activeRequestControllerRef.current?.abort();
      const controller = new AbortController();
      activeRequestControllerRef.current = controller;

      if (!silent) {
        setIsLoading(true);
      }
      setLoadError("");

      return getProductionBudgetOverview(productionId, {
        signal: controller.signal,
      })
        .then((data) => {
          handleSuccess(data, controller);
          return data;
        })
        .catch((err) => {
          handleError(err, controller);
          return null;
        })
        .finally(() => handleFinally(controller));
    },
    [productionId, handleSuccess, handleError, handleFinally]
  );

  const appendCustomDepartment = useCallback((created) => {
    const customDepartmentId = created?.custom_department_id ?? null;
    const departmentKey =
      created?.department_key ||
      (customDepartmentId !== null ? `CD:${customDepartmentId}` : null);

    const newRow = {
      department_budget_id: created?.department_budget_id ?? null,
      department_key: departmentKey,
      source_type: created?.source_type || "CUSTOM",
      department_template_id: created?.department_template_id ?? null,
      custom_department_id: customDepartmentId,
      name: created.name,
      code: created.code,
      description: created.description || "",
      is_custom: true,
      is_selected: false,
      is_active: created.is_active ?? true,
      is_department_active: created.is_department_active ?? true,
      has_budget_allocation: Boolean(created.has_budget_allocation),
      allocated_amount: created.allocated_amount ?? null,
      sort_order: created.sort_order ?? 0,
    };

    setOverview((prev) => {
      if (!prev) {
        return prev;
      }

      const existing = Array.isArray(prev.departments) ? prev.departments : [];
      const alreadyExists =
        departmentKey !== null &&
        existing.some(
          (item) =>
            item.department_key === departmentKey ||
            (customDepartmentId !== null &&
              item.custom_department_id === customDepartmentId)
        );

      const nextSummary =
        !alreadyExists && prev.summary
          ? {
              ...prev.summary,
              active_department_count:
                typeof prev.summary.active_department_count === "number"
                  ? prev.summary.active_department_count + 1
                  : prev.summary.active_department_count,
              total_department_count:
                typeof prev.summary.total_department_count === "number"
                  ? prev.summary.total_department_count + 1
                  : prev.summary.total_department_count,
            }
          : prev.summary;

      return {
        ...prev,
        summary: nextSummary,
        departments: alreadyExists
          ? existing.map((item) =>
              item.department_key === departmentKey ||
              (customDepartmentId !== null &&
                item.custom_department_id === customDepartmentId)
                ? { ...item, ...newRow }
                : item
            )
          : [...existing, newRow],
      };
    });

    return newRow;
  }, []);

  return {
    overview,
    setOverview,
    isLoading,
    loadError,
    refreshOverview,
    appendCustomDepartment,
  };
}