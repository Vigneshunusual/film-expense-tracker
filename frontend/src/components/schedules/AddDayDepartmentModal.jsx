import {
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
} from "react";

import {
  Building2,
  Check,
  Loader2,
  Plus,
  Search,
  X,
} from "lucide-react";

import {
  useAvailableScheduleDepartments,
  useCreateScheduleCustomDepartment,
} from "../../hooks/schedules/useSchedules";

import { extractApiErrorMessage } from "../../utils/productionUtils";

const isDepartmentAdded = (department, existingKeys) =>
  (department.production_department_id != null &&
    existingKeys.has(
      `PD:${String(department.production_department_id)}`
    )) ||
  (department.department_template_id != null &&
    existingKeys.has(
      `DT:${String(department.department_template_id)}`
    ));

// =========================================
// ADD DAY DEPARTMENT MODAL
// =========================================

function AddDayDepartmentModalInner({
  productionId,
  existingDepartments = [],
  isSubmitting = false,
  onAddDepartment,
  onClose,
}) {
  const titleId = useId();
  const searchId = useId();
  const nameId = useId();
  const codeId = useId();
  const descriptionId = useId();
  const notesId = useId();

  const searchRef = useRef(null);
  const nameRef = useRef(null);
  const listboxRef = useRef(null);

  // =========================================
  // FORM STATE
  // =========================================

  const [mode, setMode] = useState("existing");
  const [selectedKey, setSelectedKey] = useState("");
  const [search, setSearch] = useState("");
  const [notes, setNotes] = useState("");

  const [customName, setCustomName] = useState("");
  const [customCode, setCustomCode] = useState("");
  const [customDescription, setCustomDescription] = useState("");

  const [error, setError] = useState("");

  // =========================================
  // API HOOKS
  // =========================================

  const {
    data: availableDepartments = [],
    isLoading,
    isError,
    error: departmentsError,
    refetch,
  } = useAvailableScheduleDepartments(productionId);

  const createCustomDeptMutation =
    useCreateScheduleCustomDepartment(productionId);

  const busy =
    isSubmitting || createCustomDeptMutation.isPending;

  // =========================================
  // NORMALIZE DEPARTMENT RESPONSE
  // =========================================

  const departmentList = useMemo(() => {
    if (Array.isArray(availableDepartments)) {
      return availableDepartments;
    }

    if (Array.isArray(availableDepartments?.results)) {
      return availableDepartments.results;
    }

    return [];
  }, [availableDepartments]);

  // =========================================
  // EXISTING DEPARTMENT KEYS
  // PREVENT DUPLICATE ADDITIONS
  // =========================================

  const existingKeys = useMemo(() => {
    const keys = new Set();

    existingDepartments.forEach((department) => {
      if (department.production_department_id != null) {
        keys.add(
          `PD:${String(department.production_department_id)}`
        );
      }

      if (department.department_template_id != null) {
        keys.add(
          `DT:${String(department.department_template_id)}`
        );
      }
    });

    return keys;
  }, [existingDepartments]);

  // =========================================
  // FILTER MATCHING & AVAILABLE DEPARTMENTS
  // =========================================

  const matchingDepartments = useMemo(() => {
    const query = search.trim().toLowerCase();

    return departmentList
      .filter((department) => {
        if (!query) {
          return true;
        }

        const searchableText = `${department.name || ""} ${
          department.code || ""
        }`.toLowerCase();

        return searchableText.includes(query);
      })
      .map((department) => ({
        ...department,
        isAlreadyAdded: isDepartmentAdded(department, existingKeys),
      }));
  }, [departmentList, existingKeys, search]);

  const selectableDepartments = useMemo(
    () => matchingDepartments.filter((department) => !department.isAlreadyAdded),
    [matchingDepartments]
  );

  // =========================================
  // FOCUS INPUT WHEN MODAL OPENS
  // =========================================

  useEffect(() => {
    if (mode === "existing") {
      searchRef.current?.focus();
    } else {
      nameRef.current?.focus();
    }
  }, [mode]);

  // =========================================
  // ESCAPE KEY HANDLING
  // =========================================

  useEffect(() => {
    const handleEsc = (event) => {
      if (event.key === "Escape" && !busy) {
        onClose();
      }
    };

    document.addEventListener("keydown", handleEsc);

    return () => {
      document.removeEventListener("keydown", handleEsc);
    };
  }, [busy, onClose]);

  // =========================================
  // SWITCH MODAL MODE
  // =========================================

  const handleModeChange = (nextMode) => {
    if (busy) return;

    setMode(nextMode);
    setError("");
  };

  // =========================================
  // SUBMIT FORM
  // =========================================

  const handleSubmit = async (event) => {
    event.preventDefault();

    if (busy) return;

    setError("");

    try {
      // =====================================
      // ADD EXISTING DEPARTMENT
      // =====================================

      if (mode === "existing") {
        const picked = selectableDepartments.find(
          (department) =>
            department.department_key === selectedKey
        );

        if (!picked) {
          setError("Please select an available department to add.");
          return;
        }

        let payload;

        if (picked.production_department_id != null) {
          payload = {
            production_department_id:
              picked.production_department_id,
            notes: notes.trim(),
          };
        } else if (picked.department_template_id != null) {
          payload = {
            department_template_id:
              picked.department_template_id,
            notes: notes.trim(),
          };
        } else {
          setError(
            "The selected department has an invalid identifier."
          );
          return;
        }

        await onAddDepartment(payload);

        return;
      }

      // =====================================
      // CREATE CUSTOM DEPARTMENT
      // =====================================

      const trimmedName = customName.trim();

      if (!trimmedName) {
        setError("Custom department name is required.");
        nameRef.current?.focus();
        return;
      }

      const created =
        await createCustomDeptMutation.mutateAsync({
          name: trimmedName,
          code: customCode.trim(),
          description: customDescription.trim(),
        });

      // =====================================
      // VALIDATE CREATION RESPONSE
      // =====================================

      if (
        created?.production_department_id == null
      ) {
        throw new Error(
          "Department was created, but its ID was not returned by the server. Please refresh the department list before trying again."
        );
      }

      // =====================================
      // ADD CREATED DEPARTMENT TO SHOOTING DAY
      // =====================================

      await onAddDepartment({
        production_department_id:
          created.production_department_id,
        notes: notes.trim(),
      });
    } catch (err) {
      setError(
        extractApiErrorMessage(
          err,
          "Unable to add department. Please try again."
        )
      );
    }
  };

  // =========================================
  // RENDER
  // =========================================

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs"
      onClick={(event) => {
        if (
          event.target === event.currentTarget &&
          !busy
        ) {
          onClose();
        }
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="w-full max-w-2xl rounded-2xl border border-border bg-card p-6 text-card-foreground shadow-xl"
      >
        {/* =====================================
            HEADER
        ===================================== */}

        <div className="flex items-start justify-between gap-4 border-b border-border pb-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-500/12 text-blue-600 dark:text-blue-400">
              <Building2 size={18} />
            </div>

            <div>
              <h2
                id={titleId}
                className="text-base font-semibold text-foreground"
              >
                Add Department to Day
              </h2>

              <p className="text-xs text-muted-foreground">
                Shared across Schedule & Budget without automatic budget allocation
              </p>
            </div>
          </div>

          <button
            type="button"
            disabled={busy}
            onClick={onClose}
            aria-label="Close dialog"
            className="flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground hover:bg-accent hover:text-foreground disabled:opacity-50"
          >
            <X size={18} />
          </button>
        </div>

        {/* =====================================
            MODE SWITCHER
        ===================================== */}

        <div className="mt-4 grid grid-cols-2 gap-2 rounded-xl bg-muted p-1">
          <button
            type="button"
            disabled={busy}
            onClick={() => handleModeChange("existing")}
            aria-pressed={mode === "existing"}
            className={`h-9 rounded-lg text-xs font-semibold transition-colors disabled:opacity-50 ${
              mode === "existing"
                ? "bg-card text-blue-600 shadow-xs dark:text-blue-400"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            Select Available Department
          </button>

          <button
            type="button"
            disabled={busy}
            onClick={() => handleModeChange("custom")}
            aria-pressed={mode === "custom"}
            className={`h-9 rounded-lg text-xs font-semibold transition-colors disabled:opacity-50 ${
              mode === "custom"
                ? "bg-card text-blue-600 shadow-xs dark:text-blue-400"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            Create Custom Department
          </button>
        </div>

        {/* =====================================
            FORM
        ===================================== */}

        <form
          onSubmit={handleSubmit}
          className="mt-3.5 space-y-3"
        >
          {/* ERROR MESSAGE */}

          {error && (
            <div
              role="alert"
              className="rounded-xl border border-destructive/30 bg-destructive/10 px-3.5 py-2.5 text-sm text-destructive"
            >
              {error}
            </div>
          )}

          {/* =====================================
              EXISTING DEPARTMENT MODE
          ===================================== */}

          {mode === "existing" ? (
            <div className="space-y-2">
              {/* SEARCH */}

              <div>
                <label
                  htmlFor={searchId}
                  className="block text-sm font-medium text-foreground"
                >
                  Search Departments
                </label>

                <div className="relative mt-1">
                  <Search
                    size={16}
                    className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground"
                  />

                  <input
                    ref={searchRef}
                    id={searchId}
                    type="search"
                    value={search}
                    disabled={busy}
                    role="combobox"
                    aria-expanded="true"
                    aria-controls="day-dept-listbox"
                    aria-activedescendant={
                      selectedKey
                        ? `day-dept-opt-${selectedKey}`
                        : undefined
                    }
                    onChange={(event) => {
                      setSearch(event.target.value);
                      setSelectedKey("");
                      setError("");
                    }}
                    onKeyDown={(event) => {
                      if (
                        selectableDepartments.length === 0 ||
                        (event.key !== "ArrowDown" &&
                          event.key !== "ArrowUp")
                      ) {
                        return;
                      }

                      event.preventDefault();
                      const currentIdx = selectableDepartments.findIndex(
                        (d) => d.department_key === selectedKey
                      );
                      const nextIdx =
                        event.key === "ArrowDown"
                          ? currentIdx < selectableDepartments.length - 1
                            ? currentIdx + 1
                            : 0
                          : currentIdx > 0
                            ? currentIdx - 1
                            : selectableDepartments.length - 1;
                      const nextKey =
                        selectableDepartments[nextIdx].department_key;
                      setSelectedKey(nextKey);
                      setError("");
                      listboxRef.current
                        ?.querySelector(
                          `[data-dept-key="${CSS.escape(String(nextKey))}"]`
                        )
                        ?.scrollIntoView({ block: "nearest" });
                    }}
                    placeholder="Search built-in or custom departments..."
                    className="h-10 w-full rounded-xl border border-input bg-background pl-9 pr-3 text-sm text-foreground outline-none transition-colors focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                  />
                </div>
              </div>

              {/* LIVE FILTERED DEPARTMENT GRID */}

              <div>
                <div className="flex items-center justify-between">
                  <label
                    id="day-dept-list-label"
                    className="block text-sm font-medium text-foreground"
                  >
                    Department{" "}
                    <span className="text-destructive">*</span>
                  </label>

                  {!isLoading && !isError && (
                    <span className="text-[11px] font-normal text-muted-foreground/75">
                      {selectableDepartments.length} available
                    </span>
                  )}
                </div>

                {isLoading ? (
                  <div className="mt-1 h-36 animate-pulse rounded-xl bg-muted" />
                ) : isError ? (
                  <div className="mt-1 rounded-xl border border-destructive/30 bg-destructive/10 p-3">
                    <p className="text-sm text-destructive">
                      {extractApiErrorMessage(
                        departmentsError,
                        "Unable to load departments."
                      )}
                    </p>

                    <button
                      type="button"
                      onClick={() => refetch()}
                      className="mt-2 text-xs font-semibold text-blue-600 hover:underline dark:text-blue-400"
                    >
                      Try again
                    </button>
                  </div>
                ) : matchingDepartments.length === 0 ? (
                  <div className="mt-1 rounded-xl border border-dashed border-border bg-muted/25 px-4 py-5 text-center">
                    <p className="text-sm font-medium text-foreground">
                      No departments found
                    </p>
                    <p className="mt-1 text-xs text-muted-foreground">
                      {search.trim()
                        ? "Try another search or switch to Create Custom Department."
                        : "All available departments are already added, or create a custom department."}
                    </p>
                  </div>
                ) : (
                  <div
                    ref={listboxRef}
                    id="day-dept-listbox"
                    role="listbox"
                    aria-labelledby="day-dept-list-label"
                    className="mt-1 grid max-h-52 grid-cols-1 gap-2 overflow-y-auto rounded-xl border border-input bg-background p-2 sm:grid-cols-2 lg:grid-cols-3"
                  >
                    {matchingDepartments.map((department) => {
                      const isAdded = department.isAlreadyAdded;
                      const isSelected =
                        !isAdded &&
                        selectedKey === department.department_key;

                      return (
                        <button
                          key={department.department_key}
                          id={`day-dept-opt-${department.department_key}`}
                          data-dept-key={department.department_key}
                          type="button"
                          role="option"
                          aria-selected={isSelected}
                          aria-disabled={isAdded || busy}
                          disabled={busy || isAdded}
                          onClick={() => {
                            if (isAdded) return;
                            setSelectedKey(department.department_key);
                            setError("");
                          }}
                          className={`flex h-full min-h-[66px] flex-col justify-between gap-2 rounded-xl border p-2.5 text-left transition-colors ${
                            isAdded
                              ? "cursor-not-allowed border-border/70 bg-muted/45 opacity-70"
                              : isSelected
                                ? "border-blue-500 bg-blue-50 text-blue-700 ring-1 ring-blue-500/20 dark:border-blue-400 dark:bg-blue-500/15 dark:text-blue-300"
                                : "border-border bg-card text-foreground hover:border-blue-400/60 hover:bg-accent/50 disabled:opacity-50"
                          }`}
                        >
                          <div className="flex w-full items-start justify-between gap-1.5">
                            <span
                              className="line-clamp-1 text-[13px] font-semibold leading-snug"
                              title={department.name}
                            >
                              {department.name}
                            </span>

                            <span
                              className={`shrink-0 rounded-full border px-1.5 py-0.5 text-[10px] font-medium leading-none ${
                                department.is_custom
                                  ? "border-blue-500/25 bg-blue-500/10 text-blue-700 dark:text-blue-300"
                                  : "border-border bg-muted text-muted-foreground"
                              }`}
                            >
                              {department.is_custom
                                ? "Custom"
                                : "Built-in"}
                            </span>
                          </div>

                          <div className="flex items-center justify-between text-[11px] leading-none">
                            {isAdded ? (
                              <span className="inline-flex items-center gap-1 font-medium text-emerald-700 dark:text-emerald-400">
                                <Check size={12} />
                                <span>Already Added</span>
                              </span>
                            ) : isSelected ? (
                              <span className="inline-flex items-center gap-1 font-semibold text-blue-600 dark:text-blue-400">
                                <Check size={12} />
                                <span>Selected</span>
                              </span>
                            ) : (
                              <span className="text-muted-foreground">
                                Available
                              </span>
                            )}
                          </div>
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            </div>
          ) : (
            /* =====================================
               CREATE CUSTOM DEPARTMENT MODE
            ===================================== */

            <div className="space-y-3">
              <div>
                <label
                  htmlFor={nameId}
                  className="block text-sm font-medium text-foreground"
                >
                  Custom Department Name{" "}
                  <span className="text-destructive">*</span>
                </label>

                <input
                  ref={nameRef}
                  id={nameId}
                  type="text"
                  maxLength={150}
                  disabled={busy}
                  value={customName}
                  onChange={(event) =>
                    setCustomName(event.target.value)
                  }
                  placeholder="e.g., Drone & Aerial Unit"
                  className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3.5 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                />
              </div>

              <div>
                <label
                  htmlFor={codeId}
                  className="block text-sm font-medium text-foreground"
                >
                  Code (Optional)
                </label>

                <input
                  id={codeId}
                  type="text"
                  maxLength={100}
                  disabled={busy}
                  value={customCode}
                  onChange={(event) =>
                    setCustomCode(event.target.value)
                  }
                  placeholder="Auto-generated if blank"
                  className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3.5 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                />
              </div>

              <div>
                <label
                  htmlFor={descriptionId}
                  className="block text-sm font-medium text-foreground"
                >
                  Description (Optional)
                </label>

                <input
                  id={descriptionId}
                  type="text"
                  maxLength={1000}
                  disabled={busy}
                  value={customDescription}
                  onChange={(event) =>
                    setCustomDescription(event.target.value)
                  }
                  placeholder="Shared with Budget module"
                  className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3.5 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                />
              </div>

              <div className="rounded-xl border border-blue-500/20 bg-blue-500/5 px-3.5 py-3">
                <p className="text-xs leading-relaxed text-muted-foreground">
                  This creates a production-level custom department that can be reused in Schedule and Budget. It does not automatically create a Budget allocation.
                </p>
              </div>
            </div>
          )}

          {/* =====================================
              DAY DEPARTMENT NOTES
          ===================================== */}

          <div>
            <label
              htmlFor={notesId}
              className="block text-sm font-medium text-foreground"
            >
              Day Department Notes (Optional)
            </label>

            <input
              id={notesId}
              type="text"
              disabled={busy}
              value={notes}
              onChange={(event) =>
                setNotes(event.target.value)
              }
              placeholder="e.g., Main camera package for Day 1"
              className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3.5 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
            />
          </div>

          {/* =====================================
              FOOTER ACTIONS
          ===================================== */}

          <div className="flex items-center justify-end gap-2.5 border-t border-border pt-4">
            <button
              type="button"
              disabled={busy}
              onClick={onClose}
              className="inline-flex h-10 items-center justify-center rounded-xl border border-border bg-background px-4 text-sm font-medium text-foreground hover:bg-accent disabled:opacity-50"
            >
              Cancel
            </button>

            <button
              type="submit"
              disabled={
                busy ||
                (mode === "existing" &&
                  (isLoading ||
                    isError ||
                    !selectedKey)) ||
                (mode === "custom" && !customName.trim())
              }
              className="inline-flex h-10 items-center justify-center gap-2 rounded-xl bg-blue-600 px-5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {busy ? (
                <Loader2
                  size={15}
                  className="animate-spin"
                />
              ) : (
                <Plus size={15} />
              )}

              <span>
                {busy ? "Adding..." : "Add Department"}
              </span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// =========================================
// EXPORT
// =========================================

export default function AddDayDepartmentModal({
  isOpen,
  ...props
}) {
  if (!isOpen) return null;

  return (
    <AddDayDepartmentModalInner
      key="add-day-dept"
      {...props}
    />
  );
}