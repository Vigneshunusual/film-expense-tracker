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

  const refreshOverview = useCallback(() => {
    if (!productionId) {
      return;
    }

    activeRequestControllerRef.current?.abort();
    const controller = new AbortController();
    activeRequestControllerRef.current = controller;
    setIsLoading(true);
    setLoadError("");

    getProductionBudgetOverview(productionId, { signal: controller.signal })
      .then((data) => handleSuccess(data, controller))
      .catch((err) => handleError(err, controller))
      .finally(() => handleFinally(controller));
  }, [productionId, handleSuccess, handleError, handleFinally]);

    const appendCustomDepartment = useCallback((created) => {
    const newRow = {
      department_budget_id: created.id,
      department_template_id: null,
      name: created.name,
      code: created.code,
      description: created.description || "",
      is_custom: true,
      is_selected: true,
      is_active: created.is_active,
      allocated_amount: created.allocated_amount || "0.00",
      sort_order: created.sort_order,
    };

    setOverview((prev) => {
      if (!prev) {
        return prev;
      }
      return {
        ...prev,
        summary: prev.summary
          ? {
              ...prev.summary,
              department_count: (prev.summary.department_count ?? 0) + 1,
            }
          : prev.summary,
        departments: [...(prev.departments || []), newRow],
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