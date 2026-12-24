import {
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
} from "react";

import {
  Building2,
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
  } = useAvailableScheduleDepartments(productionId, {
    search,
  });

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
  // FILTER AVAILABLE DEPARTMENTS
  // =========================================

  const filteredAvailable = useMemo(() => {
    return departmentList.filter((department) => {
      if (
        department.production_department_id != null &&
        existingKeys.has(
          `PD:${String(department.production_department_id)}`
        )
      ) {
        return false;
      }

      if (
        department.department_template_id != null &&
        existingKeys.has(
          `DT:${String(department.department_template_id)}`
        )
      ) {
        return false;
      }

      return true;
    });
  }, [departmentList, existingKeys]);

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
        const picked = filteredAvailable.find(
          (department) =>
            department.department_key === selectedKey
        );

        if (!picked) {
          setError("Please select a department to add.");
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
        className="w-full max-w-lg rounded-2xl border border-border bg-card p-6 text-card-foreground shadow-xl"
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
          className="mt-4 space-y-4"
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
            <div className="space-y-3">
              {/* SEARCH */}

              <div>
                <label
                  htmlFor={searchId}
                  className="block text-sm font-medium text-foreground"
                >
                  Search Departments
                </label>

                <div className="relative mt-1.5">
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
                    onChange={(event) => {
                      setSearch(event.target.value);
                      setSelectedKey("");
                    }}
                    placeholder="Search built-in or custom departments..."
                    className="h-10 w-full rounded-xl border border-input bg-background pl-9 pr-3 text-sm text-foreground outline-none transition-colors focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                  />
                </div>
              </div>

              {/* DEPARTMENT SELECT */}

              <div>
                <label
                  htmlFor="day-dept-select"
                  className="block text-sm font-medium text-foreground"
                >
                  Department{" "}
                  <span className="text-destructive">*</span>
                </label>

                {isLoading ? (
                  <div className="mt-1.5 h-10 animate-pulse rounded-xl bg-muted" />
                ) : isError ? (
                  <div className="mt-1.5 rounded-xl border border-destructive/30 bg-destructive/10 p-3">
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
                ) : (
                  <select
                    id="day-dept-select"
                    value={selectedKey}
                    disabled={busy}
                    onChange={(event) =>
                      setSelectedKey(event.target.value)
                    }
                    className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none transition-colors focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                  >
                    <option value="">
                      Choose a department...
                    </option>

                    {filteredAvailable.map((department) => (
                      <option
                        key={department.department_key}
                        value={department.department_key}
                      >
                        {department.name} (
                        {department.is_custom
                          ? "Custom"
                          : "Built-in"}
                        )
                      </option>
                    ))}
                  </select>
                )}

                {!isLoading &&
                  !isError &&
                  filteredAvailable.length === 0 && (
                    <p className="mt-2 text-xs text-muted-foreground">
                      No available departments found. Try another search or create a custom department.
                    </p>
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