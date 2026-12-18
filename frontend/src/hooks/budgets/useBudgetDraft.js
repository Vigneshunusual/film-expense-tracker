import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import {
  decimalToEditableString,
  paiseToDecimalString,
  parseAllocationInput,
  parseAmountToPaise,
} from "../../utils/budgetUtils";

export function getDepartmentRowKey(row) {
  if (!row) {
    return null;
  }
  if (typeof row.department_key === "string" && row.department_key.trim()) {
    return row.department_key;
  }
  if (
    row.department_template_id !== null &&
    row.department_template_id !== undefined
  ) {
    return `DT:${row.department_template_id}`;
  }
  if (
    row.custom_department_id !== null &&
    row.custom_department_id !== undefined
  ) {
    return `CD:${row.custom_department_id}`;
  }
  if (
    row.department_budget_id !== null &&
    row.department_budget_id !== undefined
  ) {
    return `DB:${row.department_budget_id}`;
  }
  return null;
}

function buildBulkAllocationItem(dept, paise) {
  const allocated_amount = paiseToDecimalString(paise);

  if (
    dept.department_budget_id !== null &&
    dept.department_budget_id !== undefined
  ) {
    return {
      id: dept.department_budget_id,
      allocated_amount,
    };
  }

  if (
    dept.custom_department_id !== null &&
    dept.custom_department_id !== undefined
  ) {
    return {
      custom_department_id: dept.custom_department_id,
      allocated_amount,
    };
  }

  if (
    dept.department_template_id !== null &&
    dept.department_template_id !== undefined
  ) {
    return {
      department_template_id: dept.department_template_id,
      allocated_amount,
    };
  }

  return null;
}

export default function useBudgetDraft(overview) {
  const [draftMap, setDraftMap] = useState({});
  const [initialPaiseMap, setInitialPaiseMap] = useState({});
  const [shorthandNoteMap, setShorthandNoteMap] = useState({});
  const [allocSeqMap, setAllocSeqMap] = useState({});
  const [rowErrors, setRowErrors] = useState({});

  const [searchQuery, setSearchQuery] = useState("");
  const [filterMode, setFilterMode] = useState("all");

  const allocSeqCounterRef = useRef(1);
  const inputRefs = useRef({});
  const pendingFocusRef = useRef(null);

  const summary = overview?.summary || null;
  const departments = useMemo(
    () => (Array.isArray(overview?.departments) ? overview.departments : []),
    [overview]
  );

  const applyOverviewState = useCallback((data) => {
    const nextDrafts = {};
    const nextInitialPaise = {};
    const nextSeqMap = {};
    let nextSeq = 1;

    const list = Array.isArray(data?.departments) ? data.departments : [];
    for (const dept of list) {
      const key = getDepartmentRowKey(dept);
      if (!key) {
        continue;
      }
      const paise = parseAmountToPaise(dept.allocated_amount) ?? 0n;
      nextDrafts[key] = decimalToEditableString(dept.allocated_amount);
      nextInitialPaise[key] = paise;
      if (paise > 0n) {
        nextSeqMap[key] = nextSeq;
        nextSeq += 1;
      }
    }

    allocSeqCounterRef.current = nextSeq;
    setDraftMap(nextDrafts);
    setInitialPaiseMap(nextInitialPaise);
    setShorthandNoteMap({});
    setAllocSeqMap(nextSeqMap);
    setRowErrors({});
  }, []);

  const syncDepartmentDraft = useCallback((departmentOrRow) => {
    const rowKey = getDepartmentRowKey(departmentOrRow);
    if (!rowKey) {
      return;
    }

    const nextAmount = departmentOrRow?.allocated_amount ?? null;
    const nextPaise = parseAmountToPaise(nextAmount) ?? 0n;
    const nextEditable = decimalToEditableString(nextAmount);

    setDraftMap((prev) => ({
      ...prev,
      [rowKey]: nextEditable,
    }));
    setInitialPaiseMap((prev) => ({
      ...prev,
      [rowKey]: nextPaise,
    }));
    setShorthandNoteMap((prev) => {
      if (!(rowKey in prev)) {
        return prev;
      }
      const copy = { ...prev };
      delete copy[rowKey];
      return copy;
    });
    setAllocSeqMap((prev) => {
      if (nextPaise > 0n) {
        if (prev[rowKey] !== undefined) {
          return prev;
        }
        const assignedSeq = allocSeqCounterRef.current;
        allocSeqCounterRef.current += 1;
        return {
          ...prev,
          [rowKey]: assignedSeq,
        };
      }
      if (!(rowKey in prev)) {
        return prev;
      }
      const copy = { ...prev };
      delete copy[rowKey];
      return copy;
    });
    setRowErrors((prev) => {
      if (!(rowKey in prev)) {
        return prev;
      }
      const copy = { ...prev };
      delete copy[rowKey];
      return copy;
    });
  }, []);

  const resetDepartmentDraft = useCallback(
    (departmentOrRow) => {
      if (!departmentOrRow) {
        return;
      }
      syncDepartmentDraft({ ...departmentOrRow, allocated_amount: null });
    },
    [syncDepartmentDraft]
  );

  const registerCustomDepartmentDraft = useCallback(
    (newRow) => {
      if (!newRow) {
        return;
      }
      syncDepartmentDraft({
        ...newRow,
        allocated_amount: newRow.allocated_amount ?? null,
      });
    },
    [syncDepartmentDraft]
  );

  const {
    enrichedRows,
    liveTotalAllocatedPaise,
    dirtyItems,
    hasInputErrors,
    hasDraftChanges,
  } = useMemo(() => {
    let totalAllocated = 0n;
    const dirty = [];
    let anyError = false;
    let anyDraftChanged = false;
    const enriched = [];

    for (let index = 0; index < departments.length; index += 1) {
      const dept = departments[index];
      const key = getDepartmentRowKey(dept);
      const isIdentityActive = dept?.is_department_active !== false;
      const initialPaise = initialPaiseMap[key] ?? 0n;

      if (!isIdentityActive) {
        totalAllocated += initialPaise;

        enriched.push({
          dept,
          key,
          originalIndex: index,
          draftValue: decimalToEditableString(dept.allocated_amount),
          shorthandNote: "",
          error: null,
          effectivePaise: initialPaise,
          isDirty: false,
          isIdentityActive: false,
        });
        continue;
      }

      const draftValue =
        draftMap[key] ?? decimalToEditableString(dept.allocated_amount);
      const storedError = rowErrors[key] || null;
      const parsed = storedError ? null : parseAllocationInput(draftValue);

      if (storedError || parsed?.isIncompleteShorthand) {
        anyError = true;
      }

      const isValidComplete = Boolean(
        parsed && !parsed.error && parsed.paise !== null
      );

      if (!isValidComplete || parsed.paise !== initialPaise) {
        anyDraftChanged = true;
      }

      const effectivePaise = isValidComplete ? parsed.paise : initialPaise;

      totalAllocated += effectivePaise;

      const isRowDirty = isValidComplete && parsed.paise !== initialPaise;
      if (isRowDirty) {
        const payloadItem = buildBulkAllocationItem(dept, parsed.paise);
        if (payloadItem) {
          dirty.push(payloadItem);
        }
      }

      enriched.push({
        dept,
        key,
        originalIndex: index,
        draftValue,
        shorthandNote: shorthandNoteMap[key] || "",
        error: storedError,
        effectivePaise,
        isDirty: isRowDirty || !isValidComplete,
        isIdentityActive: true,
      });
    }

    return {
      enrichedRows: enriched,
      liveTotalAllocatedPaise: totalAllocated,
      dirtyItems: dirty,
      hasInputErrors: anyError,
      hasDraftChanges: anyDraftChanged,
    };
  }, [departments, draftMap, initialPaiseMap, shorthandNoteMap, rowErrors]);

  const isDirty = hasDraftChanges;

  // Warn before closing tab/reloading if unsaved edits exist.
  useEffect(() => {
    if (!isDirty) {
      return undefined;
    }

    const handleBeforeUnload = (event) => {
      event.preventDefault();
      event.returnValue = "";
    };

    window.addEventListener("beforeunload", handleBeforeUnload);
    return () => {
      window.removeEventListener("beforeunload", handleBeforeUnload);
    };
  }, [isDirty]);

  const isBudgetConfigured = Boolean(summary?.is_budget_configured);
  const totalBudgetPaise = isBudgetConfigured
    ? parseAmountToPaise(summary?.total_budget)
    : null;

  const liveUnallocatedPaise =
    totalBudgetPaise !== null
      ? totalBudgetPaise - liveTotalAllocatedPaise
      : null;

  const isOverBudget =
    totalBudgetPaise !== null && liveTotalAllocatedPaise > totalBudgetPaise;

  const excessPaise = isOverBudget
    ? liveTotalAllocatedPaise - totalBudgetPaise
    : 0n;

  const liveAllocationStatus = useMemo(() => {
    if (!isBudgetConfigured || totalBudgetPaise === null) {
      return "NOT_CONFIGURED";
    }
    if (liveTotalAllocatedPaise === 0n) {
      return "NOT_ALLOCATED";
    }
    if (liveTotalAllocatedPaise > totalBudgetPaise) {
      return "OVER_ALLOCATED";
    }
    if (liveTotalAllocatedPaise === totalBudgetPaise) {
      return "FULLY_ALLOCATED";
    }
    return "UNDER_ALLOCATED";
  }, [isBudgetConfigured, totalBudgetPaise, liveTotalAllocatedPaise]);

  const activeEnrichedRows = useMemo(
    () => enrichedRows.filter((row) => row.isIdentityActive),
    [enrichedRows]
  );

  const totalDeptCount = activeEnrichedRows.length;
  const allocatedCountAll = activeEnrichedRows.filter(
    (row) => row.effectivePaise > 0n
  ).length;
  const unallocatedCountAll = totalDeptCount - allocatedCountAll;

  const { allocatedRows, unallocatedRows, inactivePreservedRows } =
    useMemo(() => {
      const query = searchQuery.trim().toLowerCase();

      const matching = enrichedRows.filter((row) => {
        if (query) {
          const matchesName = row.dept.name.toLowerCase().includes(query);
          const matchesCode = row.dept.code.toLowerCase().includes(query);
          if (!matchesName && !matchesCode) {
            return false;
          }
        }

        if (!row.isIdentityActive) {
          return filterMode !== "not_allocated" && row.effectivePaise > 0n;
        }

        if (filterMode === "allocated") {
          return row.effectivePaise > 0n;
        }
        if (filterMode === "not_allocated") {
          return row.effectivePaise === 0n;
        }
        return true;
      });

      const allocated = matching
        .filter((row) => row.isIdentityActive && row.effectivePaise > 0n)
        .sort((a, b) => {
          const seqA = allocSeqMap[a.key] ?? Number.MAX_SAFE_INTEGER;
          const seqB = allocSeqMap[b.key] ?? Number.MAX_SAFE_INTEGER;
          if (seqA !== seqB) {
            return seqA - seqB;
          }
          return a.originalIndex - b.originalIndex;
        });

      const unallocated = matching
        .filter((row) => row.isIdentityActive && row.effectivePaise === 0n)
        .sort((a, b) => a.originalIndex - b.originalIndex);

      const inactivePreserved = matching
        .filter((row) => !row.isIdentityActive && row.effectivePaise > 0n)
        .sort((a, b) => a.originalIndex - b.originalIndex);

      return {
        allocatedRows: allocated,
        unallocatedRows: unallocated,
        inactivePreservedRows: inactivePreserved,
      };
    }, [enrichedRows, searchQuery, filterMode, allocSeqMap]);

  // Synchronously preserve input focus & caret position when a row moves
  // between Other departments and Allocated departments.
  useLayoutEffect(() => {
    const pending = pendingFocusRef.current;
    if (!pending) {
      return;
    }
    pendingFocusRef.current = null;

    const targetInput = inputRefs.current[pending.key];
    if (!targetInput) {
      return;
    }

    try {
      if (document.activeElement !== targetInput) {
        targetInput.dataset.restoringFocus = "1";
        targetInput.focus();
      }

      if (
        typeof pending.start === "number" &&
        typeof pending.end === "number" &&
        typeof targetInput.setSelectionRange === "function"
      ) {
        try {
          targetInput.setSelectionRange(pending.start, pending.end);
        } catch {
          // Ignore selection errors on unsupported input states.
        }
      }
    } finally {
      delete targetInput.dataset.restoringFocus;
    }
  }, [allocatedRows, unallocatedRows]);

  const registerInputRef = useCallback((rowKey, el) => {
    if (el) {
      inputRefs.current[rowKey] = el;
    } else {
      delete inputRefs.current[rowKey];
    }
  }, []);

  const syncAllocationSequence = useCallback(
    (rowKey, nextPaise) => {
      if (nextPaise > 0n) {
        if (allocSeqMap[rowKey] === undefined) {
          const assignedSeq = allocSeqCounterRef.current;
          allocSeqCounterRef.current += 1;
          setAllocSeqMap((prev) =>
            prev[rowKey] !== undefined
              ? prev
              : {
                  ...prev,
                  [rowKey]: assignedSeq,
                }
          );
        }
      } else {
        setAllocSeqMap((prev) => {
          if (prev[rowKey] === undefined) {
            return prev;
          }
          const copy = { ...prev };
          delete copy[rowKey];
          return copy;
        });
      }
    },
    [allocSeqMap]
  );

  const handleAmountChange = useCallback(
    (rowKey, currentEffectivePaise, event) => {
      const nextValue = event.target.value;
      const selStart = event.target.selectionStart;
      const selEnd = event.target.selectionEnd;

      const parsed = parseAllocationInput(nextValue);
      const visibleError = parsed.isIncompleteShorthand ? null : parsed.error;

      setDraftMap((prev) => ({
        ...prev,
        [rowKey]: nextValue,
      }));

      setShorthandNoteMap((prev) => {
        if (!prev[rowKey]) {
          return prev;
        }
        const copy = { ...prev };
        delete copy[rowKey];
        return copy;
      });

      setRowErrors((prev) => {
        if (!visibleError && !prev[rowKey]) {
          return prev;
        }
        const copy = { ...prev };
        if (visibleError) {
          copy[rowKey] = visibleError;
        } else {
          delete copy[rowKey];
        }
        return copy;
      });

      const fallbackPaise = initialPaiseMap[rowKey] ?? 0n;
      const nextEffectivePaise =
        !parsed.error && parsed.paise !== null ? parsed.paise : fallbackPaise;

      const wasAllocated = currentEffectivePaise > 0n;
      const willBeAllocated = nextEffectivePaise > 0n;

      if (wasAllocated !== willBeAllocated) {
        pendingFocusRef.current = {
          key: rowKey,
          start: selStart,
          end: selEnd,
        };
      }

      syncAllocationSequence(rowKey, nextEffectivePaise);
    },
    [initialPaiseMap, syncAllocationSequence]
  );

  const handleAmountBlur = useCallback(
    (rowKey) => {
      const raw = draftMap[rowKey];
      if (raw === undefined || String(raw).trim() === "") {
        setDraftMap((prev) => ({
          ...prev,
          [rowKey]: "0",
        }));
        setShorthandNoteMap((prev) => {
          if (!prev[rowKey]) {
            return prev;
          }
          const copy = { ...prev };
          delete copy[rowKey];
          return copy;
        });
        setRowErrors((prev) => {
          if (!prev[rowKey]) {
            return prev;
          }
          const copy = { ...prev };
          delete copy[rowKey];
          return copy;
        });
        syncAllocationSequence(rowKey, 0n);
        return;
      }

      const parsed = parseAllocationInput(raw);
      if (parsed.error || parsed.paise === null) {
        setRowErrors((prev) => ({
          ...prev,
          [rowKey]: parsed.error || "Enter a valid amount.",
        }));
        return;
      }

      const normalized = decimalToEditableString(
        paiseToDecimalString(parsed.paise)
      );

      if (normalized !== raw) {
        setDraftMap((prev) => ({
          ...prev,
          [rowKey]: normalized,
        }));
      }

      if (parsed.isShorthand && parsed.shorthandLabel) {
        setShorthandNoteMap((prev) => ({
          ...prev,
          [rowKey]: parsed.shorthandLabel,
        }));
      }

      syncAllocationSequence(rowKey, parsed.paise);
    },
    [draftMap, syncAllocationSequence]
  );

  const resetDraft = useCallback(() => {
    if (!overview) {
      return;
    }
    applyOverviewState(overview);
  }, [overview, applyOverviewState]);

  return {
    applyOverviewState,
    registerCustomDepartmentDraft,
    resetDepartmentDraft,
    syncDepartmentDraft,
    resetDraft,
    searchQuery,
    setSearchQuery,
    filterMode,
    setFilterMode,
    totalDeptCount,
    allocatedCountAll,
    unallocatedCountAll,
    allocatedRows,
    unallocatedRows,
    inactivePreservedRows,
    isBudgetConfigured,
    totalBudgetPaise,
    liveTotalAllocatedPaise,
    liveUnallocatedPaise,
    isOverBudget,
    excessPaise,
    liveAllocationStatus,
    dirtyItems,
    isDirty,
    hasInputErrors,
    registerInputRef,
    handleAmountChange,
    handleAmountBlur,
  };
}