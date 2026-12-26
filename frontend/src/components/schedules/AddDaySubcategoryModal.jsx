import {
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
} from "react";

import {
  Loader2,
  Plus,
  Tag,
  X,
} from "lucide-react";

import {
  useCreateProductionCustomSubcategory,
} from "../../hooks/schedules/useSchedules";

import {
  extractApiErrorMessage,
} from "../../utils/productionUtils";
import {
  detectSubcategoryLayout,
  SUBCATEGORY_LAYOUT_OPTIONS,
} from "../../utils/scheduleUtils";

// =========================================
// ADD DAY SUBCATEGORY MODAL
// =========================================

function AddDaySubcategoryModalInner({
  productionId,
  dayDeptEstimate,
  isSubmitting = false,
  onAddSubcategory,
  onClose,
}) {
  const titleId = useId();
  const templateId = useId();
  const customId = useId();
  const newNameId = useId();

  const nameRef = useRef(null);

  // =========================================
  // FORM STATE
  // =========================================

  const [sourceMode, setSourceMode] = useState("builtin");

  const [selectedTemplateId, setSelectedTemplateId] =
    useState("");

  const [selectedCustomId, setSelectedCustomId] =
    useState("");

  const [newCustomName, setNewCustomName] =
    useState("");

  const [newCustomLayout, setNewCustomLayout] =
    useState("STANDARD");

  const [error, setError] = useState("");

  // =========================================
  // API MUTATION
  // =========================================

  const createCustomSubcatMutation =
    useCreateProductionCustomSubcategory(productionId);

  const busy =
    isSubmitting ||
    createCustomSubcatMutation.isPending;

  // =========================================
  // EXISTING SUBCATEGORIES
  // =========================================

  const existingSubcats = useMemo(
    () => dayDeptEstimate?.subcategories || [],
    [dayDeptEstimate]
  );

  // =========================================
  // AVAILABLE BUILT-IN TEMPLATES
  // =========================================

  const availableTemplates = useMemo(() => {
    const usedIds = new Set(
      existingSubcats
        .map((subcategory) =>
          subcategory.subcategory_template_id
        )
        .filter((id) => id != null)
        .map(String)
    );

    return (
      dayDeptEstimate?.available_subcategory_templates || []
    ).filter(
      (template) => !usedIds.has(String(template.id))
    );
  }, [dayDeptEstimate, existingSubcats]);

  // =========================================
  // AVAILABLE CUSTOM SUBCATEGORIES
  // =========================================

  const availableCustoms = useMemo(() => {
    const usedIds = new Set(
      existingSubcats
        .map((subcategory) =>
          subcategory.custom_subcategory_id
        )
        .filter((id) => id != null)
        .map(String)
    );

    return (
      dayDeptEstimate?.available_custom_subcategories || []
    ).filter(
      (subcategory) => !usedIds.has(String(subcategory.id))
    );
  }, [dayDeptEstimate, existingSubcats]);

  // =========================================
  // DETERMINE EFFECTIVE MODE
  // CUSTOM DEPARTMENTS USE CUSTOM SUBCATEGORIES
  // =========================================

  const effectiveMode =
    dayDeptEstimate?.is_custom &&
    sourceMode === "builtin"
      ? "new_custom"
      : sourceMode;

  // =========================================
  // FOCUS INPUT WHEN MODE CHANGES
  // =========================================

  useEffect(() => {
    if (effectiveMode === "new_custom") {
      nameRef.current?.focus();
    }
  }, [effectiveMode]);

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
      document.removeEventListener(
        "keydown",
        handleEsc
      );
    };
  }, [busy, onClose]);

  // =========================================
  // CHANGE SOURCE MODE
  // =========================================

  const handleModeChange = (nextMode) => {
    if (busy) return;

    setSourceMode(nextMode);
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
      // ADD BUILT-IN SUBCATEGORY
      // =====================================

      if (effectiveMode === "builtin") {
        if (!selectedTemplateId) {
          setError(
            "Please select a built-in subcategory."
          );
          return;
        }

        const selectedTemplate =
          availableTemplates.find(
            (template) =>
              String(template.id) ===
              String(selectedTemplateId)
          );

        if (!selectedTemplate) {
          setError(
            "The selected subcategory is no longer available. Please refresh and try again."
          );
          return;
        }

        await onAddSubcategory({
          subcategory_template_id:
            Number(selectedTemplateId),
        });

        return;
      }

      // =====================================
      // ADD EXISTING CUSTOM SUBCATEGORY
      // =====================================

      if (effectiveMode === "existing_custom") {
        if (!selectedCustomId) {
          setError(
            "Please select a custom subcategory."
          );
          return;
        }

        const selectedCustom =
          availableCustoms.find(
            (subcategory) =>
              String(subcategory.id) ===
              String(selectedCustomId)
          );

        if (!selectedCustom) {
          setError(
            "The selected custom subcategory is no longer available."
          );
          return;
        }

        await onAddSubcategory({
          custom_subcategory_id:
            Number(selectedCustomId),
        });

        return;
      }

      // =====================================
      // CREATE NEW CUSTOM SUBCATEGORY
      // =====================================

      const trimmedName = newCustomName.trim();

      if (!trimmedName) {
        setError(
          "Subcategory name is required."
        );

        nameRef.current?.focus();

        return;
      }

      const productionDepartmentId =
        dayDeptEstimate?.production_department_id;

      if (productionDepartmentId == null) {
        setError(
          "Unable to identify the production department."
        );

        return;
      }

      const created =
        await createCustomSubcatMutation.mutateAsync({
          production_department_id:
            productionDepartmentId,

          name: trimmedName,

          layout_type: newCustomLayout,
        });

      // =====================================
      // VALIDATE API RESPONSE
      // =====================================

      if (created?.id == null) {
        throw new Error(
          "The custom subcategory was created, but its ID was not returned by the server."
        );
      }

      // =====================================
      // ADD CUSTOM SUBCATEGORY TO DAY
      // =====================================

      await onAddSubcategory({
        custom_subcategory_id: created.id,
      });
    } catch (err) {
      setError(
        extractApiErrorMessage(
          err,
          "Unable to add subcategory. Please try again."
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
        className="w-full max-w-md rounded-2xl border border-border bg-card p-6 text-card-foreground shadow-xl"
      >
        {/* =====================================
            HEADER
        ===================================== */}

        <div className="flex items-start justify-between gap-4 border-b border-border pb-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-500/12 text-blue-600 dark:text-blue-400">
              <Tag size={17} />
            </div>

            <div>
              <h2
                id={titleId}
                className="text-base font-semibold text-foreground"
              >
                Add Subcategory — {dayDeptEstimate?.name}
              </h2>

              <p className="text-xs text-muted-foreground">
                Built-in template or reusable production custom subcategory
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
            SOURCE MODE SWITCHER
        ===================================== */}

        <div className="mt-4 flex flex-wrap gap-1.5 rounded-xl bg-muted p-1">
          {!dayDeptEstimate?.is_custom && (
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                handleModeChange("builtin")
              }
              aria-pressed={
                effectiveMode === "builtin"
              }
              className={`flex-1 rounded-lg px-2 py-2 text-xs font-semibold transition-colors disabled:opacity-50 ${
                effectiveMode === "builtin"
                  ? "bg-card text-blue-600 shadow-xs dark:text-blue-400"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              Built-in
            </button>
          )}

          <button
            type="button"
            disabled={busy}
            onClick={() =>
              handleModeChange("existing_custom")
            }
            aria-pressed={
              effectiveMode === "existing_custom"
            }
            className={`flex-1 rounded-lg px-2 py-2 text-xs font-semibold transition-colors disabled:opacity-50 ${
              effectiveMode === "existing_custom"
                ? "bg-card text-blue-600 shadow-xs dark:text-blue-400"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            Saved Custom
          </button>

          <button
            type="button"
            disabled={busy}
            onClick={() =>
              handleModeChange("new_custom")
            }
            aria-pressed={
              effectiveMode === "new_custom"
            }
            className={`flex-1 rounded-lg px-2 py-2 text-xs font-semibold transition-colors disabled:opacity-50 ${
              effectiveMode === "new_custom"
                ? "bg-card text-blue-600 shadow-xs dark:text-blue-400"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            New Custom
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
              BUILT-IN SUBCATEGORY
          ===================================== */}

          {effectiveMode === "builtin" && (
            <div>
              <label
                htmlFor={templateId}
                className="block text-sm font-medium text-foreground"
              >
                Built-in Subcategory Template{" "}
                <span className="text-destructive">*</span>
              </label>

              <select
                id={templateId}
                value={selectedTemplateId}
                disabled={busy}
                onChange={(event) =>
                  setSelectedTemplateId(
                    event.target.value
                  )
                }
                className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
              >
                <option value="">
                  Choose built-in subcategory...
                </option>

                {availableTemplates.map((template) => (
                  <option
                    key={template.id}
                    value={template.id}
                  >
                    {template.name}
                  </option>
                ))}
              </select>

              {availableTemplates.length === 0 && (
                <p className="mt-2 text-xs text-muted-foreground">
                  All available built-in subcategories have already been added.
                </p>
              )}
            </div>
          )}

          {/* =====================================
              EXISTING CUSTOM SUBCATEGORY
          ===================================== */}

          {effectiveMode === "existing_custom" && (
            <div>
              <label
                htmlFor={customId}
                className="block text-sm font-medium text-foreground"
              >
                Reusable Custom Subcategory{" "}
                <span className="text-destructive">*</span>
              </label>

              <select
                id={customId}
                value={selectedCustomId}
                disabled={busy}
                onChange={(event) =>
                  setSelectedCustomId(
                    event.target.value
                  )
                }
                className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
              >
                <option value="">
                  Choose saved custom subcategory...
                </option>

                {availableCustoms.map((subcategory) => {
                  const savedLayout = detectSubcategoryLayout(subcategory);
                  const layoutLabel =
                    savedLayout === "BATTA"
                      ? "Batta"
                      : savedLayout === "HIRE"
                        ? "Hire"
                        : "Standard";
                  return (
                    <option
                      key={subcategory.id}
                      value={subcategory.id}
                    >
                      {subcategory.name} ({layoutLabel})
                    </option>
                  );
                })}
              </select>

              {selectedCustomId && (
                (() => {
                  const chosen = availableCustoms.find(
                    (item) => String(item.id) === String(selectedCustomId)
                  );
                  if (!chosen) return null;
                  const savedLayout = detectSubcategoryLayout(chosen);
                  const label =
                    savedLayout === "BATTA"
                      ? "Batta"
                      : savedLayout === "HIRE"
                        ? "Hire"
                        : "Standard";
                  return (
                    <p className="mt-2 text-xs text-muted-foreground">
                      Saved layout:{" "}
                      <span className="font-semibold text-blue-600 dark:text-blue-400">
                        {label}
                      </span>{" "}
                      (applied automatically)
                    </p>
                  );
                })()
              )}

              {availableCustoms.length === 0 && (
                <p className="mt-2 text-xs text-muted-foreground">
                  No saved custom subcategories are available under this department yet.
                </p>
              )}
            </div>
          )}

          {/* =====================================
              CREATE NEW CUSTOM SUBCATEGORY
          ===================================== */}

          {effectiveMode === "new_custom" && (
            <div className="space-y-4">
              <div>
                <label
                  htmlFor={newNameId}
                  className="block text-sm font-medium text-foreground"
                >
                  New Custom Subcategory Name{" "}
                  <span className="text-destructive">*</span>
                </label>

                <input
                  ref={nameRef}
                  id={newNameId}
                  type="text"
                  maxLength={150}
                  disabled={busy}
                  value={newCustomName}
                  onChange={(event) =>
                    setNewCustomName(event.target.value)
                  }
                  placeholder="e.g., Diesel & Fuel or Anamorphic Prime Package"
                  className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3.5 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                />
              </div>

              <div>
                <span className="block text-sm font-medium text-foreground">
                  Entry Layout <span className="text-destructive">*</span>
                </span>
                <div className="mt-1.5 grid grid-cols-3 gap-2">
                  {SUBCATEGORY_LAYOUT_OPTIONS.map((option) => {
                    const isActive = newCustomLayout === option.value;
                    return (
                      <button
                        key={option.value}
                        type="button"
                        disabled={busy}
                        onClick={() => {
                          setNewCustomLayout(option.value);
                          setError("");
                        }}
                        aria-pressed={isActive}
                        className={`rounded-xl border px-3 py-2 text-left transition-colors disabled:opacity-50 ${
                          isActive
                            ? "border-blue-600 bg-blue-500/[0.08] text-blue-700 dark:border-blue-500 dark:text-blue-300"
                            : "border-border bg-background text-foreground hover:bg-accent"
                        }`}
                      >
                        <div className="text-xs font-semibold">
                          {option.label}
                        </div>
                        <div className="mt-0.5 text-[10px] leading-tight text-muted-foreground">
                          {option.value === "HIRE"
                            ? "Equipment / Qty × Rate"
                            : option.value === "BATTA"
                              ? "Person / Call Sheets"
                              : "General Expenses"}
                        </div>
                      </button>
                    );
                  })}
                </div>
                <p className="mt-1.5 text-xs text-muted-foreground">
                  Saved for reuse across shooting days under this department.
                </p>
              </div>
            </div>
          )}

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
                (effectiveMode === "builtin" &&
                  (!selectedTemplateId ||
                    availableTemplates.length === 0)) ||
                (effectiveMode === "existing_custom" &&
                  (!selectedCustomId ||
                    availableCustoms.length === 0)) ||
                (effectiveMode === "new_custom" &&
                  !newCustomName.trim())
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
                {busy ? "Adding..." : "Add Subcategory"}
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

export default function AddDaySubcategoryModal({
  isOpen,
  ...props
}) {
  if (!isOpen || !props.dayDeptEstimate) {
    return null;
  }

  return (
    <AddDaySubcategoryModalInner
      key={`add-sub-${props.dayDeptEstimate.id}`}
      {...props}
    />
  );
}