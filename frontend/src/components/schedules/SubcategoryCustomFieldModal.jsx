import { useEffect, useId, useState } from "react";
import { Loader2, Pencil, Plus, SlidersHorizontal, Trash2, X } from "lucide-react";

import { extractApiErrorMessage } from "../../utils/productionUtils";
import {
  CUSTOM_FIELD_EFFECT_OPTIONS,
  detectSubcategoryLayout,
} from "../../utils/scheduleUtils";

const HIRE_QUICK_SUGGESTIONS = [
  { label: "Rental Days", effect: "INFO" },
  { label: "Transport", effect: "ADDITIVE" },
  { label: "Discount", effect: "DEDUCTION" },
  { label: "Additional Charges", effect: "ADDITIVE" },
];

const BATTA_QUICK_SUGGESTIONS = [
  { label: "Breakfast Allowance", effect: "ADDITIVE" },
  { label: "Lunch Allowance", effect: "ADDITIVE" },
  { label: "Dinner Allowance", effect: "ADDITIVE" },
  { label: "Petrol", effect: "ADDITIVE" },
  { label: "Night Allowance", effect: "ADDITIVE" },
  { label: "Extra Travel", effect: "ADDITIVE" },
];

const STANDARD_QUICK_SUGGESTIONS = [
  { label: "Additional Charge", effect: "ADDITIVE" },
  { label: "Discount", effect: "DEDUCTION" },
  { label: "Bill Reference", effect: "INFO" },
  { label: "Vendor Note", effect: "INFO" },
];

function SubcategoryCustomFieldModalInner({
  subcategory,
  isSaving = false,
  onAddField,
  onUpdateField,
  onDeleteField,
  onClose,
}) {
  const titleId = useId();
  const layout = detectSubcategoryLayout(subcategory);
  const existingFields = Array.isArray(subcategory?.custom_fields)
    ? subcategory.custom_fields
    : [];

  const [newLabel, setNewLabel] = useState("");
  const [newEffect, setNewEffect] = useState(
    layout === "BATTA" ? "ADDITIVE" : "ADDITIVE"
  );
  const [editingKey, setEditingKey] = useState(null);
  const [editLabel, setEditLabel] = useState("");
  const [editEffect, setEditEffect] = useState("ADDITIVE");
  const [error, setError] = useState("");

  useEffect(() => {
    const handleEsc = (event) => {
      if (event.key === "Escape" && !isSaving) {
        onClose();
      }
    };
    document.addEventListener("keydown", handleEsc);
    return () => document.removeEventListener("keydown", handleEsc);
  }, [isSaving, onClose]);

  const suggestions =
    layout === "BATTA"
      ? BATTA_QUICK_SUGGESTIONS
      : layout === "HIRE"
        ? HIRE_QUICK_SUGGESTIONS
        : STANDARD_QUICK_SUGGESTIONS;

  const handleCreate = async (event) => {
    event.preventDefault();
    if (isSaving) return;
    const trimmed = newLabel.trim();
    if (!trimmed) {
      setError("Enter a column / field name.");
      return;
    }
    setError("");
    try {
      await onAddField({
        label: trimmed,
        effect: newEffect,
      });
      setNewLabel("");
      setNewEffect("ADDITIVE");
    } catch (err) {
      setError(extractApiErrorMessage(err, "Unable to add custom field."));
    }
  };

  const handleSaveEdit = async (fieldKey) => {
    if (isSaving) return;
    const trimmed = editLabel.trim();
    if (!trimmed) {
      setError("Field name cannot be empty.");
      return;
    }
    setError("");
    try {
      await onUpdateField({
        fieldKey,
        payload: {
          label: trimmed,
          effect: editEffect,
        },
      });
      setEditingKey(null);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Unable to update custom field."));
    }
  };

  const handleRemoveField = async (fieldKey) => {
    if (isSaving) return;
    setError("");
    try {
      await onDeleteField({ fieldKey });
      if (editingKey === fieldKey) setEditingKey(null);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Unable to remove custom field."));
    }
  };

  const getEffectBadge = (effect) => {
    if (effect === "DEDUCTION") {
      return {
        text: "Subtract Discount (₹)",
        cls: "border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-300",
      };
    }
    if (effect === "INFO") {
      return {
        text: "Detail / Note",
        cls: "border-slate-500/30 bg-slate-500/10 text-slate-700 dark:text-slate-300",
      };
    }
    return {
      text: "Add to Total (₹)",
      cls: "border-blue-500/30 bg-blue-500/10 text-blue-700 dark:text-blue-300",
    };
  };

  return (
    <div
      className="fixed inset-0 z-[60] flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs"
      onClick={(event) => {
        if (event.target === event.currentTarget && !isSaving) {
          onClose();
        }
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="flex max-h-[88vh] w-full max-w-lg flex-col rounded-2xl border border-border bg-card text-card-foreground shadow-xl"
      >
        <div className="flex items-start justify-between gap-4 border-b border-border px-5 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-blue-500/12 text-blue-600 dark:text-blue-400">
              <SlidersHorizontal size={17} />
            </div>
            <div>
              <h2 id={titleId} className="text-base font-semibold text-foreground">
                {layout === "BATTA"
                  ? "Batta Custom Fields"
                  : layout === "HIRE"
                    ? "Hire Custom Fields"
                    : "Standard Custom Fields"}
              </h2>
              <p className="text-xs text-muted-foreground">
                {subcategory?.name} • Saved persistently on this shooting day
              </p>
            </div>
          </div>

          <button
            type="button"
            disabled={isSaving}
            onClick={onClose}
            aria-label="Close custom fields dialog"
            className="flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground hover:bg-accent hover:text-foreground disabled:opacity-50"
          >
            <X size={17} />
          </button>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto px-5 py-4">
          {error && (
            <div
              role="alert"
              className="rounded-xl border border-destructive/30 bg-destructive/10 px-3.5 py-2.5 text-xs text-destructive"
            >
              {error}
            </div>
          )}

          {/* Add New Field Form */}
          <form
            onSubmit={handleCreate}
            className="space-y-3 rounded-xl border border-slate-200 bg-slate-50/70 p-3.5 dark:border-slate-800 dark:bg-slate-900/40"
          >
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-12">
              <div className="sm:col-span-7">
                <label
                  htmlFor="custom-field-label"
                  className="block text-xs font-medium text-foreground"
                >
                  Field Name <span className="text-destructive">*</span>
                </label>
                <input
                  id="custom-field-label"
                  type="text"
                  maxLength={60}
                  disabled={isSaving}
                  value={newLabel}
                  onChange={(event) => {
                    setNewLabel(event.target.value);
                    setError("");
                  }}
                  placeholder={
                    layout === "BATTA"
                      ? "e.g., Night Allowance"
                      : "e.g., Transport / Rental Days"
                  }
                  className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-3 text-xs text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                />
              </div>

              <div className="sm:col-span-5">
                <label
                  htmlFor="custom-field-effect"
                  className="block text-xs font-medium text-foreground"
                >
                  Calculation Rule
                </label>
                <select
                  id="custom-field-effect"
                  disabled={isSaving}
                  value={newEffect}
                  onChange={(event) => setNewEffect(event.target.value)}
                  className="mt-1 h-9 w-full rounded-lg border border-input bg-background px-2.5 text-xs text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                >
                  {CUSTOM_FIELD_EFFECT_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Quick Suggestions */}
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-[11px] text-muted-foreground">Suggestions:</span>
              {suggestions.map((item) => (
                <button
                  key={item.label}
                  type="button"
                  disabled={isSaving}
                  onClick={() => {
                    setNewLabel(item.label);
                    setNewEffect(item.effect);
                    setError("");
                  }}
                  className="rounded-md border border-border bg-background px-2 py-0.5 text-[11px] font-medium text-foreground transition-colors hover:border-blue-500/40 hover:bg-blue-500/[0.06]"
                >
                  + {item.label}
                </button>
              ))}
            </div>

            <div className="flex justify-end">
              <button
                type="submit"
                disabled={isSaving || !newLabel.trim()}
                className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
              >
                {isSaving ? (
                  <Loader2 size={13} className="animate-spin" />
                ) : (
                  <Plus size={13} />
                )}
                <span>Add Field</span>
              </button>
            </div>
          </form>

          {/* Existing Saved Fields */}
          <div className="space-y-2">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
              Saved Custom Columns ({existingFields.length})
            </h3>

            {existingFields.length === 0 ? (
              <p className="rounded-xl border border-dashed border-border px-4 py-4 text-center text-xs text-muted-foreground">
                No custom columns added to {subcategory?.name} yet.
              </p>
            ) : (
              <div className="divide-y divide-border rounded-xl border border-border bg-background">
                {existingFields.map((field) => {
                  const isEditing = editingKey === field.key;
                  const badge = getEffectBadge(field.effect);

                  return (
                    <div
                      key={field.key}
                      className="flex flex-wrap items-center justify-between gap-2 px-3.5 py-2.5"
                    >
                      {isEditing ? (
                        <div className="flex flex-1 flex-wrap items-center gap-2">
                          <input
                            type="text"
                            maxLength={60}
                            disabled={isSaving}
                            value={editLabel}
                            onChange={(e) => setEditLabel(e.target.value)}
                            className="h-8 min-w-[140px] flex-1 rounded-lg border border-input bg-background px-2.5 text-xs text-foreground outline-none focus:border-blue-600"
                          />
                          <select
                            disabled={isSaving}
                            value={editEffect}
                            onChange={(e) => setEditEffect(e.target.value)}
                            className="h-8 rounded-lg border border-input bg-background px-2 text-xs text-foreground"
                          >
                            {CUSTOM_FIELD_EFFECT_OPTIONS.map((opt) => (
                              <option key={opt.value} value={opt.value}>
                                {opt.label}
                              </option>
                            ))}
                          </select>
                          <button
                            type="button"
                            disabled={isSaving}
                            onClick={() => handleSaveEdit(field.key)}
                            className="h-8 rounded-lg bg-blue-600 px-2.5 text-xs font-semibold text-white hover:bg-blue-700"
                          >
                            Save
                          </button>
                          <button
                            type="button"
                            disabled={isSaving}
                            onClick={() => setEditingKey(null)}
                            className="h-8 rounded-lg border border-border px-2.5 text-xs font-medium text-foreground hover:bg-accent"
                          >
                            Cancel
                          </button>
                        </div>
                      ) : (
                        <>
                          <div className="flex min-w-0 items-center gap-2">
                            <span className="truncate text-xs font-semibold text-foreground">
                              {field.label}
                            </span>
                            <span
                              className={`inline-flex rounded-full border px-2 py-0.5 text-[10px] font-semibold ${badge.cls}`}
                            >
                              {badge.text}
                            </span>
                          </div>

                          <div className="flex items-center gap-1">
                            <button
                              type="button"
                              disabled={isSaving}
                              onClick={() => {
                                setEditingKey(field.key);
                                setEditLabel(field.label);
                                setEditEffect(field.effect || "ADDITIVE");
                                setError("");
                              }}
                              aria-label={`Edit ${field.label}`}
                              title="Rename or change calculation rule"
                              className="flex h-7 w-7 items-center justify-center rounded-lg text-blue-600 hover:bg-blue-500/10 dark:text-blue-400"
                            >
                              <Pencil size={13} />
                            </button>
                            <button
                              type="button"
                              disabled={isSaving}
                              onClick={() => handleRemoveField(field.key)}
                              aria-label={`Remove ${field.label}`}
                              title="Remove custom column and recalculate items"
                              className="flex h-7 w-7 items-center justify-center rounded-lg text-destructive hover:bg-destructive/10"
                            >
                              <Trash2 size={13} />
                            </button>
                          </div>
                        </>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>

        <div className="flex justify-end border-t border-border px-5 py-3">
          <button
            type="button"
            disabled={isSaving}
            onClick={onClose}
            className="inline-flex h-9 items-center justify-center rounded-xl border border-border bg-background px-4 text-xs font-semibold text-foreground hover:bg-accent"
          >
            Done
          </button>
        </div>
      </div>
    </div>
  );
}

export default function SubcategoryCustomFieldModal({ isOpen, ...props }) {
  if (!isOpen) return null;
  return (
    <SubcategoryCustomFieldModalInner
      key={`custom-fields-${props.subcategory?.id || "none"}`}
      {...props}
    />
  );
}
