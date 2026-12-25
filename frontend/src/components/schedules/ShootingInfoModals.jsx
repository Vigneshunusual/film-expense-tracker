import { useEffect, useId, useState } from "react";
import { Loader2, Plus, Trash2, X } from "lucide-react";

import { extractApiErrorMessage } from "../../utils/productionUtils";

const TIME_OF_DAY_OPTIONS = [
  { value: "DAY", label: "Day" },
  { value: "NIGHT", label: "Night" },
  { value: "MORNING", label: "Morning" },
  { value: "EVENING", label: "Evening" },
];

const SCENE_STATUS_OPTIONS = [
  { value: "PLANNED", label: "Planned" },
  { value: "SHOT", label: "Shot" },
  { value: "PARTIAL", label: "Partial" },
  { value: "DEFERRED", label: "Deferred" },
];

const ARTIST_CATEGORY_OPTIONS = [
  { value: "PRIMARY", label: "Primary Artist" },
  { value: "OTHER", label: "Other Artist" },
];

const EQUIPMENT_TYPE_OPTIONS = [
  { value: "CAMERA", label: "Camera" },
  { value: "LENS", label: "Lens" },
  { value: "SPECIAL_EQUIPMENT", label: "Special Equipment" },
  { value: "LIGHTING", label: "Lighting" },
  { value: "SOUND", label: "Sound" },
  { value: "OTHER", label: "Other" },
];

const normalizeCallSheet = (cs) => ({
  call_time_label: (cs?.call_time_label || "").trim(),
  special_makeup: (cs?.special_makeup || "").trim(),
  juniors_note: (cs?.juniors_note || "").trim(),
  rental_costumes_note: (cs?.rental_costumes_note || "").trim(),
  special_props: (cs?.special_props || "").trim(),
  action_vehicles: (cs?.action_vehicles || "").trim(),
  passing_vehicles: (cs?.passing_vehicles || "").trim(),
  stunt_requirements: (cs?.stunt_requirements || "").trim(),
  remarks: (cs?.remarks || "").trim(),
});

const normalizeSceneRow = (sc) => ({
  scene_number: (sc?.scene_number || "").trim(),
  setup_label: (sc?.setup_label || "").trim(),
  location_id: sc?.location_id ? String(sc.location_id) : "",
  location_name: sc?.location_id ? "" : (sc?.location_name || "").trim(),
  time_of_day: sc?.time_of_day || "DAY",
  scene_status: sc?.scene_status || "PLANNED",
  shoot_timing: (sc?.shoot_timing || "").trim(),
  characters_text: (sc?.characters_text || "").trim(),
  scene_description: (sc?.scene_description || "").trim(),
});

const normalizeArtistRow = (a) => ({
  artist_name: (a?.artist_name || "").trim(),
  artist_category: a?.artist_category || "PRIMARY",
  character_name: (a?.character_name || "").trim(),
  makeup_time: (a?.makeup_time || "").trim(),
  on_set_time: (a?.on_set_time || "").trim(),
});

const normalizeLocationRow = (loc) => ({
  location_name: (loc?.location_name || "").trim(),
  address_or_notes: (loc?.address_or_notes || "").trim(),
});

const normalizeEquipmentRow = (eq) => ({
  equipment_type: eq?.equipment_type || "CAMERA",
  equipment_name: (eq?.equipment_name || "").trim(),
  quantity: String(eq?.quantity ?? 1).trim(),
  notes: (eq?.notes || "").trim(),
});

const hasSceneValue = (row) =>
  Boolean(
    row.scene_number.trim() ||
      row.setup_label.trim() ||
      row.location_id ||
      row.location_name.trim() ||
      row.shoot_timing.trim() ||
      row.characters_text.trim() ||
      row.scene_description.trim() ||
      row.time_of_day !== "DAY" ||
      row.scene_status !== "PLANNED"
  );

const hasArtistValue = (row) =>
  Boolean(
    row.artist_name.trim() ||
      row.character_name.trim() ||
      row.makeup_time.trim() ||
      row.on_set_time.trim() ||
      row.artist_category !== "PRIMARY"
  );

const hasLocationValue = (row) =>
  Boolean(row.location_name.trim() || row.address_or_notes.trim());

const hasEquipmentValue = (row) =>
  Boolean(
    row.equipment_name.trim() ||
      row.notes.trim() ||
      row.equipment_type !== "CAMERA" ||
      String(row.quantity ?? "1").trim() !== "1"
  );

function RemoveRowConfirmModal({
  isOpen,
  title,
  subtitle,
  description,
  confirmLabel,
  onConfirm,
  onCancel,
}) {
  const titleId = useId();
  const descriptionId = useId();

  useEffect(() => {
    if (!isOpen) return undefined;

    const handleKeyDown = (e) => {
      if (e.key === "Escape") {
        e.stopPropagation();
        onCancel();
      }
    };

    document.addEventListener("keydown", handleKeyDown, true);
    return () => document.removeEventListener("keydown", handleKeyDown, true);
  }, [isOpen, onCancel]);

  if (!isOpen) return null;

  return (
    <div
      className="fixed inset-0 z-[60] flex items-center justify-center bg-slate-950/50 px-4 py-6 backdrop-blur-[2px]"
      role="presentation"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) {
          onCancel();
        }
      }}
    >
      <div
        role="alertdialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={descriptionId}
        className="w-full max-w-md rounded-2xl border border-border bg-card p-6 text-card-foreground shadow-2xl"
      >
        <div className="flex items-start justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-red-500/10 text-red-600 dark:text-red-400">
              <Trash2 size={20} />
            </div>

            <div>
              <h3 id={titleId} className="text-lg font-semibold text-foreground">
                {title}
              </h3>

              {subtitle && (
                <p className="mt-0.5 text-xs text-muted-foreground">
                  {subtitle}
                </p>
              )}
            </div>
          </div>

          <button
            type="button"
            onClick={onCancel}
            aria-label="Close confirmation"
            className="rounded-lg p-1.5 text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
          >
            <X size={18} />
          </button>
        </div>

        <p
          id={descriptionId}
          className="mt-5 text-sm leading-6 text-muted-foreground"
        >
          {description}
        </p>

        <div className="mt-6 flex justify-end gap-2.5">
          <button
            type="button"
            onClick={onCancel}
            className="inline-flex h-10 items-center justify-center rounded-xl border border-border bg-background px-4 text-sm font-medium text-foreground transition-colors hover:bg-accent"
          >
            Cancel
          </button>

          <button
            type="button"
            onClick={onConfirm}
            className="inline-flex h-10 items-center justify-center gap-2 rounded-xl bg-red-600 px-4 text-sm font-semibold text-white transition-colors hover:bg-red-700"
          >
            <Trash2 size={14} />
            <span>{confirmLabel}</span>
          </button>
        </div>
      </div>
    </div>
  );
}

function ModalShell({
  title,
  subtitle,
  isSubmitting,
  isReadOnly,
  hasChanges = true,
  isOverlayOpen = false,
  error,
  onClose,
  onSave,
  saveLabel = "Save Changes",
  children,
}) {
  const titleId = useId();

  useEffect(() => {
    const handleEsc = (e) => {
      if (e.key === "Escape" && !isSubmitting && !isOverlayOpen) {
        onClose();
      }
    };
    document.addEventListener("keydown", handleEsc);
    return () => document.removeEventListener("keydown", handleEsc);
  }, [isSubmitting, isOverlayOpen, onClose]);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs"
      onClick={(e) => {
        if (e.target === e.currentTarget && !isSubmitting) {
          onClose();
        }
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="flex max-h-[90vh] w-full max-w-3xl flex-col rounded-2xl border border-border bg-card text-card-foreground shadow-xl"
      >
        <div className="flex items-start justify-between gap-4 border-b border-border px-6 py-4">
          <div>
            <h2 id={titleId} className="text-lg font-semibold text-foreground">
              {title}
            </h2>
            {subtitle && (
              <p className="mt-0.5 text-sm text-muted-foreground">{subtitle}</p>
            )}
          </div>
          <button
            type="button"
            disabled={isSubmitting}
            onClick={onClose}
            aria-label="Close dialog"
            className="flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-accent hover:text-foreground disabled:opacity-50"
          >
            <X size={18} />
          </button>
        </div>

        <form onSubmit={onSave} className="flex min-h-0 flex-1 flex-col">
          <div className="flex-1 space-y-4 overflow-y-auto px-6 py-5">
            {error && (
              <div className="rounded-xl border border-destructive/30 bg-destructive/10 px-3.5 py-2.5 text-sm text-destructive">
                {error}
              </div>
            )}
            {children}
          </div>

          <div className="flex items-center justify-end gap-2.5 border-t border-border px-6 py-4">
            <button
              type="button"
              disabled={isSubmitting}
              onClick={onClose}
              className="inline-flex h-10 items-center justify-center rounded-xl border border-border bg-background px-4 text-sm font-medium text-foreground transition-colors hover:bg-accent disabled:opacity-50"
            >
              {isReadOnly ? "Close" : "Cancel"}
            </button>
            {!isReadOnly && (
              <button
                type="submit"
                disabled={isSubmitting || !hasChanges}
                className="inline-flex h-10 items-center justify-center gap-2 rounded-xl bg-blue-600 px-5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {isSubmitting && <Loader2 size={15} className="animate-spin" />}
                <span>{saveLabel}</span>
              </button>
            )}
          </div>
        </form>
      </div>
    </div>
  );
}

const inputCls =
  "mt-1 h-9 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none transition-colors focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 disabled:opacity-60";

const textareaCls =
  "mt-1 w-full rounded-xl border border-input bg-background px-3 py-2 text-sm text-foreground outline-none transition-colors focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 disabled:opacity-60";

function AddRowButton({ label, disabled, disabledTitle, onClick }) {
  return (
    <button
      type="button"
      disabled={disabled}
      title={disabled ? disabledTitle : label}
      onClick={onClick}
      className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-blue-500/35 bg-blue-500/[0.06] px-3.5 text-xs font-semibold text-blue-700 transition-colors hover:bg-blue-600 hover:text-white disabled:cursor-not-allowed disabled:opacity-45 disabled:hover:bg-blue-500/[0.06] disabled:hover:text-blue-700 dark:text-blue-300 dark:disabled:hover:text-blue-300"
    >
      <Plus size={14} />
      <span>{label}</span>
    </button>
  );
}

/* 1. CALL SHEET EDITOR */
function CallSheetEditorInner({
  dayNumber,
  initialCallSheet,
  isReadOnly,
  isSubmitting,
  onSave,
  onClose,
}) {
  const [form, setForm] = useState({
    call_time_label: initialCallSheet?.call_time_label || "",
    special_makeup: initialCallSheet?.special_makeup || "",
    juniors_note: initialCallSheet?.juniors_note || "",
    rental_costumes_note: initialCallSheet?.rental_costumes_note || "",
    special_props: initialCallSheet?.special_props || "",
    action_vehicles: initialCallSheet?.action_vehicles || "",
    passing_vehicles: initialCallSheet?.passing_vehicles || "",
    stunt_requirements: initialCallSheet?.stunt_requirements || "",
    remarks: initialCallSheet?.remarks || "",
  });
  const [error, setError] = useState("");

  const hasChanges =
    JSON.stringify(normalizeCallSheet(form)) !==
    JSON.stringify(normalizeCallSheet(initialCallSheet));

  const handleChange = (key, value) => {
    setForm((prev) => ({ ...prev, [key]: value }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (isReadOnly || isSubmitting || !hasChanges) return;
    setError("");
    try {
      await onSave({ call_sheet: form });
    } catch (err) {
      setError(extractApiErrorMessage(err, "Unable to save call sheet."));
    }
  };

  return (
    <ModalShell
      title={`Call Sheet — Day ${dayNumber}`}
      subtitle="Call times, special requirements, vehicles, and unit remarks."
      isSubmitting={isSubmitting}
      isReadOnly={isReadOnly}
      hasChanges={hasChanges}
      error={error}
      onClose={onClose}
      onSave={handleSubmit}
      saveLabel="Save Call Sheet"
    >
      <div>
        <label className="block text-xs font-semibold text-foreground">
          Call Time Label
        </label>
        <input
          type="text"
          maxLength={80}
          disabled={isReadOnly || isSubmitting}
          value={form.call_time_label}
          onChange={(e) => handleChange("call_time_label", e.target.value)}
          placeholder="e.g., 06:00 AM – 06:30 PM"
          className={inputCls}
        />
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div>
          <label className="block text-xs font-semibold text-foreground">
            Special Makeup
          </label>
          <textarea
            rows={2}
            disabled={isReadOnly || isSubmitting}
            value={form.special_makeup}
            onChange={(e) => handleChange("special_makeup", e.target.value)}
            className={textareaCls}
          />
        </div>
        <div>
          <label className="block text-xs font-semibold text-foreground">
            Junior Artists Note
          </label>
          <textarea
            rows={2}
            disabled={isReadOnly || isSubmitting}
            value={form.juniors_note}
            onChange={(e) => handleChange("juniors_note", e.target.value)}
            className={textareaCls}
          />
        </div>
        <div>
          <label className="block text-xs font-semibold text-foreground">
            Rental Costumes
          </label>
          <textarea
            rows={2}
            disabled={isReadOnly || isSubmitting}
            value={form.rental_costumes_note}
            onChange={(e) =>
              handleChange("rental_costumes_note", e.target.value)
            }
            className={textareaCls}
          />
        </div>
        <div>
          <label className="block text-xs font-semibold text-foreground">
            Special Props
          </label>
          <textarea
            rows={2}
            disabled={isReadOnly || isSubmitting}
            value={form.special_props}
            onChange={(e) => handleChange("special_props", e.target.value)}
            className={textareaCls}
          />
        </div>
        <div>
          <label className="block text-xs font-semibold text-foreground">
            Action Vehicles
          </label>
          <textarea
            rows={2}
            disabled={isReadOnly || isSubmitting}
            value={form.action_vehicles}
            onChange={(e) => handleChange("action_vehicles", e.target.value)}
            className={textareaCls}
          />
        </div>
        <div>
          <label className="block text-xs font-semibold text-foreground">
            Passing Vehicles
          </label>
          <textarea
            rows={2}
            disabled={isReadOnly || isSubmitting}
            value={form.passing_vehicles}
            onChange={(e) => handleChange("passing_vehicles", e.target.value)}
            className={textareaCls}
          />
        </div>
      </div>

      <div>
        <label className="block text-xs font-semibold text-foreground">
          Stunt Requirements
        </label>
        <textarea
          rows={2}
          disabled={isReadOnly || isSubmitting}
          value={form.stunt_requirements}
          onChange={(e) => handleChange("stunt_requirements", e.target.value)}
          className={textareaCls}
        />
      </div>

      <div>
        <label className="block text-xs font-semibold text-foreground">
          General Remarks
        </label>
        <textarea
          rows={2}
          disabled={isReadOnly || isSubmitting}
          value={form.remarks}
          onChange={(e) => handleChange("remarks", e.target.value)}
          className={textareaCls}
        />
      </div>
    </ModalShell>
  );
}

/* 2. SCENES EDITOR */
function ScenesEditorInner({
  dayNumber,
  initialScenes,
  locations,
  isReadOnly,
  isSubmitting,
  onSave,
  onClose,
}) {
  const [rows, setRows] = useState(() =>
    (initialScenes || []).map((sc) => ({
      scene_number: sc.scene_number || "",
      setup_label: sc.setup_label || "",
      location_id: sc.location_id ? String(sc.location_id) : "",
      location_name: sc.location_name || "",
      time_of_day: sc.time_of_day || "DAY",
      scene_status: sc.scene_status || "PLANNED",
      shoot_timing: sc.shoot_timing || "",
      characters_text: sc.characters_text || "",
      scene_description: sc.scene_description || "",
    }))
  );
  const [error, setError] = useState("");
  const [pendingRemoveIdx, setPendingRemoveIdx] = useState(null);

  const hasChanges =
    JSON.stringify(rows.map(normalizeSceneRow)) !==
    JSON.stringify((initialScenes || []).map(normalizeSceneRow));

  const canAddRow = rows.every((r) => r.scene_number.trim() !== "");

  const addRow = () => {
    if (!canAddRow) return;
    setRows((prev) => [
      ...prev,
      {
        scene_number: "",
        setup_label: "",
        location_id: "",
        location_name: "",
        time_of_day: "DAY",
        scene_status: "PLANNED",
        shoot_timing: "",
        characters_text: "",
        scene_description: "",
      },
    ]);
  };

  const updateRow = (idx, field, value) => {
    setRows((prev) =>
      prev.map((row, i) => (i === idx ? { ...row, [field]: value } : row))
    );
  };

  const removeRow = (idx) => {
    const targetRow = rows[idx];
    if (targetRow && hasSceneValue(targetRow)) {
      setPendingRemoveIdx(idx);
      return;
    }
    setRows((prev) => prev.filter((_, i) => i !== idx));
  };

  const confirmRemoveRow = () => {
    if (pendingRemoveIdx === null) return;
    setRows((prev) => prev.filter((_, i) => i !== pendingRemoveIdx));
    setPendingRemoveIdx(null);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (isReadOnly || isSubmitting || !hasChanges) return;

    for (let i = 0; i < rows.length; i += 1) {
      if (!rows[i].scene_number.trim()) {
        setError(`Scene #${i + 1} must have a scene number.`);
        return;
      }
    }

    setError("");
    try {
      await onSave({
        scenes: rows.map((row, idx) => ({
          scene_number: row.scene_number.trim(),
          setup_label: row.setup_label.trim(),
          location_id: row.location_id ? Number(row.location_id) : null,
          location_name: row.location_id ? "" : row.location_name.trim(),
          time_of_day: row.time_of_day,
          scene_status: row.scene_status,
          shoot_timing: row.shoot_timing.trim(),
          characters_text: row.characters_text.trim(),
          scene_description: row.scene_description.trim(),
          sort_order: (idx + 1) * 10,
        })),
      });
    } catch (err) {
      setError(extractApiErrorMessage(err, "Unable to save scenes."));
    }
  };

  const pendingScene =
    pendingRemoveIdx !== null ? rows[pendingRemoveIdx] : null;
  const pendingSceneLabel = pendingScene?.scene_number?.trim()
    ? `Scene ${pendingScene.scene_number.trim()}`
    : pendingRemoveIdx !== null
      ? `Scene #${pendingRemoveIdx + 1}`
      : "";

  return (
    <>
      <ModalShell
        title={`Scenes — Day ${dayNumber}`}
        subtitle="Add and manage scenes planned for this shooting day."
        isSubmitting={isSubmitting}
        isReadOnly={isReadOnly}
        hasChanges={hasChanges}
        isOverlayOpen={pendingRemoveIdx !== null}
        error={error}
        onClose={onClose}
        onSave={handleSubmit}
        saveLabel="Save Scenes"
      >
      {rows.length === 0 ? (
        <p className="rounded-xl border border-dashed border-border p-6 text-center text-sm text-muted-foreground">
          No scenes added yet.
        </p>
      ) : (
        <div className="space-y-4">
          {rows.map((row, idx) => (
            <div
              key={idx}
              className="rounded-xl border border-slate-200 bg-slate-50/60 p-4 dark:border-slate-800 dark:bg-slate-900/40"
            >
              <div className="mb-3 flex items-center justify-between">
                <span className="text-xs font-semibold uppercase tracking-wide text-blue-600 dark:text-blue-400">
                  Scene #{idx + 1}
                </span>
                {!isReadOnly && (
                  <button
                    type="button"
                    onClick={() => removeRow(idx)}
                    className="inline-flex items-center gap-1 text-xs font-medium text-destructive hover:underline"
                  >
                    <Trash2 size={13} />
                    Remove
                  </button>
                )}
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div>
                  <label className="block text-xs font-medium text-foreground">
                    Scene Number <span className="text-destructive">*</span>
                  </label>
                  <input
                    type="text"
                    maxLength={50}
                    disabled={isReadOnly || isSubmitting}
                    value={row.scene_number}
                    onChange={(e) =>
                      updateRow(idx, "scene_number", e.target.value)
                    }
                    placeholder="e.g., 12A"
                    className={inputCls}
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-foreground">
                    Time of Day
                  </label>
                  <select
                    disabled={isReadOnly || isSubmitting}
                    value={row.time_of_day}
                    onChange={(e) =>
                      updateRow(idx, "time_of_day", e.target.value)
                    }
                    className={inputCls}
                  >
                    {TIME_OF_DAY_OPTIONS.map((o) => (
                      <option key={o.value} value={o.value}>
                        {o.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-medium text-foreground">
                    Scene Status
                  </label>
                  <select
                    disabled={isReadOnly || isSubmitting}
                    value={row.scene_status}
                    onChange={(e) =>
                      updateRow(idx, "scene_status", e.target.value)
                    }
                    className={inputCls}
                  >
                    {SCENE_STATUS_OPTIONS.map((o) => (
                      <option key={o.value} value={o.value}>
                        {o.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-medium text-foreground">
                    Location
                  </label>
                  <select
                    disabled={isReadOnly || isSubmitting}
                    value={row.location_id}
                    onChange={(e) =>
                      updateRow(idx, "location_id", e.target.value)
                    }
                    className={inputCls}
                  >
                    <option value="">Custom / New location name...</option>
                    {(locations || []).map((loc) => (
                      <option key={loc.id} value={loc.id}>
                        {loc.location_name}
                      </option>
                    ))}
                  </select>
                  {!row.location_id && (
                    <input
                      type="text"
                      maxLength={200}
                      disabled={isReadOnly || isSubmitting}
                      value={row.location_name}
                      onChange={(e) =>
                        updateRow(idx, "location_name", e.target.value)
                      }
                      placeholder="Optional new location name"
                      className={inputCls}
                    />
                  )}
                </div>

                <div>
                  <label className="block text-xs font-medium text-foreground">
                    Setup Label & Shoot Timing
                  </label>
                  <div className="grid grid-cols-2 gap-2">
                    <input
                      type="text"
                      maxLength={200}
                      disabled={isReadOnly || isSubmitting}
                      value={row.setup_label}
                      onChange={(e) =>
                        updateRow(idx, "setup_label", e.target.value)
                      }
                      placeholder="Setup A"
                      className={inputCls}
                    />
                    <input
                      type="text"
                      maxLength={80}
                      disabled={isReadOnly || isSubmitting}
                      value={row.shoot_timing}
                      onChange={(e) =>
                        updateRow(idx, "shoot_timing", e.target.value)
                      }
                      placeholder="09:00 - 12:00"
                      className={inputCls}
                    />
                  </div>
                </div>
              </div>

              <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-medium text-foreground">
                    Characters
                  </label>
                  <input
                    type="text"
                    disabled={isReadOnly || isSubmitting}
                    value={row.characters_text}
                    onChange={(e) =>
                      updateRow(idx, "characters_text", e.target.value)
                    }
                    placeholder="e.g., Hero, Villain"
                    className={inputCls}
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-foreground">
                    Description
                  </label>
                  <input
                    type="text"
                    disabled={isReadOnly || isSubmitting}
                    value={row.scene_description}
                    onChange={(e) =>
                      updateRow(idx, "scene_description", e.target.value)
                    }
                    placeholder="Scene action brief..."
                    className={inputCls}
                  />
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {!isReadOnly && (
        <AddRowButton
          label="Add Scene"
          disabled={isSubmitting || !canAddRow}
          disabledTitle="Enter a scene number before adding another scene"
          onClick={addRow}
        />
      )}
    </ModalShell>

      <RemoveRowConfirmModal
        isOpen={pendingRemoveIdx !== null}
        title={`Remove ${pendingSceneLabel}?`}
        subtitle={`Remove from Day ${dayNumber}`}
        description={`Are you sure you want to remove ${pendingSceneLabel}? Changes will apply when you click Save Scenes.`}
        confirmLabel="Remove Scene"
        onConfirm={confirmRemoveRow}
        onCancel={() => setPendingRemoveIdx(null)}
      />
    </>
  );
}

/* 3. ARTISTS EDITOR */
function ArtistsEditorInner({
  dayNumber,
  initialArtists,
  isReadOnly,
  isSubmitting,
  onSave,
  onClose,
}) {
  const [rows, setRows] = useState(() =>
    (initialArtists || []).map((a) => ({
      artist_name: a.artist_name || "",
      artist_category: a.artist_category || "PRIMARY",
      character_name: a.character_name || "",
      makeup_time: a.makeup_time || "",
      on_set_time: a.on_set_time || "",
    }))
  );
  const [error, setError] = useState("");
  const [pendingRemoveIdx, setPendingRemoveIdx] = useState(null);

  const hasChanges =
    JSON.stringify(rows.map(normalizeArtistRow)) !==
    JSON.stringify((initialArtists || []).map(normalizeArtistRow));

  const canAddRow = rows.every((r) => r.artist_name.trim() !== "");

  const addRow = () => {
    if (!canAddRow) return;
    setRows((prev) => [
      ...prev,
      {
        artist_name: "",
        artist_category: "PRIMARY",
        character_name: "",
        makeup_time: "",
        on_set_time: "",
      },
    ]);
  };

  const updateRow = (idx, field, value) => {
    setRows((prev) =>
      prev.map((row, i) => (i === idx ? { ...row, [field]: value } : row))
    );
  };

  const removeRow = (idx) => {
    const targetRow = rows[idx];
    if (targetRow && hasArtistValue(targetRow)) {
      setPendingRemoveIdx(idx);
      return;
    }
    setRows((prev) => prev.filter((_, i) => i !== idx));
  };

  const confirmRemoveRow = () => {
    if (pendingRemoveIdx === null) return;
    setRows((prev) => prev.filter((_, i) => i !== pendingRemoveIdx));
    setPendingRemoveIdx(null);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (isReadOnly || isSubmitting || !hasChanges) return;

    for (let i = 0; i < rows.length; i += 1) {
      if (!rows[i].artist_name.trim()) {
        setError(`Artist #${i + 1} must have an artist name.`);
        return;
      }
    }

    setError("");
    try {
      await onSave({
        artists: rows.map((row, idx) => ({
          artist_name: row.artist_name.trim(),
          artist_category: row.artist_category,
          character_name: row.character_name.trim(),
          makeup_time: row.makeup_time.trim(),
          on_set_time: row.on_set_time.trim(),
          sort_order: (idx + 1) * 10,
        })),
      });
    } catch (err) {
      setError(extractApiErrorMessage(err, "Unable to save artists."));
    }
  };

  const pendingArtist =
    pendingRemoveIdx !== null ? rows[pendingRemoveIdx] : null;
  const pendingArtistLabel =
    pendingArtist?.artist_name?.trim() ||
    (pendingRemoveIdx !== null ? `Artist #${pendingRemoveIdx + 1}` : "");

  return (
    <>
      <ModalShell
        title={`Artists — Day ${dayNumber}`}
        subtitle="Manage artist call times, roles, and makeup reporting times."
        isSubmitting={isSubmitting}
        isReadOnly={isReadOnly}
        hasChanges={hasChanges}
        isOverlayOpen={pendingRemoveIdx !== null}
        error={error}
        onClose={onClose}
        onSave={handleSubmit}
        saveLabel="Save Artists"
      >
      {rows.length === 0 ? (
        <p className="rounded-xl border border-dashed border-border p-6 text-center text-sm text-muted-foreground">
          No artists assigned to this day yet.
        </p>
      ) : (
        <div className="space-y-3">
          {rows.map((row, idx) => (
            <div
              key={idx}
              className="rounded-xl border border-slate-200 bg-slate-50/60 p-4 dark:border-slate-800 dark:bg-slate-900/40"
            >
              <div className="mb-2.5 flex items-center justify-between">
                <span className="text-xs font-semibold uppercase tracking-wide text-blue-600 dark:text-blue-400">
                  Artist #{idx + 1}
                </span>
                {!isReadOnly && (
                  <button
                    type="button"
                    onClick={() => removeRow(idx)}
                    className="inline-flex items-center gap-1 text-xs font-medium text-destructive hover:underline"
                  >
                    <Trash2 size={13} />
                    Remove
                  </button>
                )}
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div>
                  <label className="block text-xs font-medium text-foreground">
                    Artist Name <span className="text-destructive">*</span>
                  </label>
                  <input
                    type="text"
                    maxLength={150}
                    disabled={isReadOnly || isSubmitting}
                    value={row.artist_name}
                    onChange={(e) =>
                      updateRow(idx, "artist_name", e.target.value)
                    }
                    className={inputCls}
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-foreground">
                    Category
                  </label>
                  <select
                    disabled={isReadOnly || isSubmitting}
                    value={row.artist_category}
                    onChange={(e) =>
                      updateRow(idx, "artist_category", e.target.value)
                    }
                    className={inputCls}
                  >
                    {ARTIST_CATEGORY_OPTIONS.map((o) => (
                      <option key={o.value} value={o.value}>
                        {o.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-foreground">
                    Character Name
                  </label>
                  <input
                    type="text"
                    maxLength={150}
                    disabled={isReadOnly || isSubmitting}
                    value={row.character_name}
                    onChange={(e) =>
                      updateRow(idx, "character_name", e.target.value)
                    }
                    className={inputCls}
                  />
                </div>
              </div>

              <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-medium text-foreground">
                    Makeup Time
                  </label>
                  <input
                    type="text"
                    maxLength={40}
                    disabled={isReadOnly || isSubmitting}
                    value={row.makeup_time}
                    onChange={(e) =>
                      updateRow(idx, "makeup_time", e.target.value)
                    }
                    placeholder="e.g., 06:30 AM"
                    className={inputCls}
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-foreground">
                    On-Set Time
                  </label>
                  <input
                    type="text"
                    maxLength={40}
                    disabled={isReadOnly || isSubmitting}
                    value={row.on_set_time}
                    onChange={(e) =>
                      updateRow(idx, "on_set_time", e.target.value)
                    }
                    placeholder="e.g., 07:45 AM"
                    className={inputCls}
                  />
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {!isReadOnly && (
        <AddRowButton
          label="Add Artist"
          disabled={isSubmitting || !canAddRow}
          disabledTitle="Enter an artist name before adding another artist"
          onClick={addRow}
        />
      )}
    </ModalShell>

      <RemoveRowConfirmModal
        isOpen={pendingRemoveIdx !== null}
        title={`Remove ${pendingArtistLabel}?`}
        subtitle={`Remove from Day ${dayNumber}`}
        description={`Are you sure you want to remove "${pendingArtistLabel}"? Changes will apply when you click Save Artists.`}
        confirmLabel="Remove Artist"
        onConfirm={confirmRemoveRow}
        onCancel={() => setPendingRemoveIdx(null)}
      />
    </>
  );
}

/* 4. LOCATIONS EDITOR */
function LocationsEditorInner({
  dayNumber,
  initialLocations,
  isReadOnly,
  isSubmitting,
  onSave,
  onClose,
}) {
  const [rows, setRows] = useState(() =>
    (initialLocations || []).map((loc) => ({
      location_name: loc.location_name || "",
      address_or_notes: loc.address_or_notes || "",
    }))
  );
  const [error, setError] = useState("");
  const [pendingRemoveIdx, setPendingRemoveIdx] = useState(null);

  const hasChanges =
    JSON.stringify(rows.map(normalizeLocationRow)) !==
    JSON.stringify((initialLocations || []).map(normalizeLocationRow));

  const canAddRow = rows.every((r) => r.location_name.trim() !== "");

  const addRow = () => {
    if (!canAddRow) return;
    setRows((prev) => [...prev, { location_name: "", address_or_notes: "" }]);
  };

  const updateRow = (idx, field, value) => {
    setRows((prev) =>
      prev.map((row, i) => (i === idx ? { ...row, [field]: value } : row))
    );
  };

  const removeRow = (idx) => {
    const targetRow = rows[idx];
    if (targetRow && hasLocationValue(targetRow)) {
      setPendingRemoveIdx(idx);
      return;
    }
    setRows((prev) => prev.filter((_, i) => i !== idx));
  };

  const confirmRemoveRow = () => {
    if (pendingRemoveIdx === null) return;
    setRows((prev) => prev.filter((_, i) => i !== pendingRemoveIdx));
    setPendingRemoveIdx(null);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (isReadOnly || isSubmitting || !hasChanges) return;

    for (let i = 0; i < rows.length; i += 1) {
      if (!rows[i].location_name.trim()) {
        setError(`Location #${i + 1} must have a location name.`);
        return;
      }
    }

    setError("");
    try {
      await onSave({
        locations: rows.map((row, idx) => ({
          location_name: row.location_name.trim(),
          address_or_notes: row.address_or_notes.trim(),
          sort_order: (idx + 1) * 10,
        })),
      });
    } catch (err) {
      setError(extractApiErrorMessage(err, "Unable to save locations."));
    }
  };

  const pendingLocation =
    pendingRemoveIdx !== null ? rows[pendingRemoveIdx] : null;
  const pendingLocationLabel =
    pendingLocation?.location_name?.trim() ||
    (pendingRemoveIdx !== null ? `Location #${pendingRemoveIdx + 1}` : "");

  return (
    <>
      <ModalShell
        title={`Locations — Day ${dayNumber}`}
        subtitle="Manage shooting locations and address notes (first location is primary)."
        isSubmitting={isSubmitting}
        isReadOnly={isReadOnly}
        hasChanges={hasChanges}
        isOverlayOpen={pendingRemoveIdx !== null}
        error={error}
        onClose={onClose}
        onSave={handleSubmit}
        saveLabel="Save Locations"
      >
      {rows.length === 0 ? (
        <p className="rounded-xl border border-dashed border-border p-6 text-center text-sm text-muted-foreground">
          No locations added yet.
        </p>
      ) : (
        <div className="space-y-3">
          {rows.map((row, idx) => (
            <div
              key={idx}
              className="rounded-xl border border-slate-200 bg-slate-50/60 p-4 dark:border-slate-800 dark:bg-slate-900/40"
            >
              <div className="mb-2.5 flex items-center justify-between">
                <span className="text-xs font-semibold uppercase tracking-wide text-blue-600 dark:text-blue-400">
                  Location #{idx + 1} {idx === 0 ? "(Primary)" : ""}
                </span>
                {!isReadOnly && (
                  <button
                    type="button"
                    onClick={() => removeRow(idx)}
                    className="inline-flex items-center gap-1 text-xs font-medium text-destructive hover:underline"
                  >
                    <Trash2 size={13} />
                    Remove
                  </button>
                )}
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-medium text-foreground">
                    Location Name <span className="text-destructive">*</span>
                  </label>
                  <input
                    type="text"
                    maxLength={200}
                    disabled={isReadOnly || isSubmitting}
                    value={row.location_name}
                    onChange={(e) =>
                      updateRow(idx, "location_name", e.target.value)
                    }
                    placeholder="e.g., Studio Club, M Square"
                    className={inputCls}
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-foreground">
                    Address or Notes
                  </label>
                  <input
                    type="text"
                    disabled={isReadOnly || isSubmitting}
                    value={row.address_or_notes}
                    onChange={(e) =>
                      updateRow(idx, "address_or_notes", e.target.value)
                    }
                    placeholder="Gate entry, parking, contact..."
                    className={inputCls}
                  />
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {!isReadOnly && (
        <AddRowButton
          label="Add Location"
          disabled={isSubmitting || !canAddRow}
          disabledTitle="Enter a location name before adding another location"
          onClick={addRow}
        />
      )}
    </ModalShell>

      <RemoveRowConfirmModal
        isOpen={pendingRemoveIdx !== null}
        title={`Remove ${pendingLocationLabel}?`}
        subtitle={`Remove from Day ${dayNumber}`}
        description={`Are you sure you want to remove "${pendingLocationLabel}"? Changes will apply when you click Save Locations.`}
        confirmLabel="Remove Location"
        onConfirm={confirmRemoveRow}
        onCancel={() => setPendingRemoveIdx(null)}
      />
    </>
  );
}

/* 5. EQUIPMENT REQUIREMENTS EDITOR */
function EquipmentEditorInner({
  dayNumber,
  initialEquipment,
  isReadOnly,
  isSubmitting,
  onSave,
  onClose,
}) {
  const [rows, setRows] = useState(() =>
    (initialEquipment || []).map((eq) => ({
      equipment_type: eq.equipment_type || "CAMERA",
      equipment_name: eq.equipment_name || "",
      quantity: String(eq.quantity ?? 1),
      notes: eq.notes || "",
    }))
  );
  const [error, setError] = useState("");
  const [pendingRemoveIdx, setPendingRemoveIdx] = useState(null);

  const hasChanges =
    JSON.stringify(rows.map(normalizeEquipmentRow)) !==
    JSON.stringify((initialEquipment || []).map(normalizeEquipmentRow));

  const canAddRow = rows.every((r) => r.equipment_name.trim() !== "");

  const addRow = () => {
    if (!canAddRow) return;
    setRows((prev) => [
      ...prev,
      { equipment_type: "CAMERA", equipment_name: "", quantity: "1", notes: "" },
    ]);
  };

  const updateRow = (idx, field, value) => {
    setRows((prev) =>
      prev.map((row, i) => (i === idx ? { ...row, [field]: value } : row))
    );
  };

  const removeRow = (idx) => {
    const targetRow = rows[idx];
    if (targetRow && hasEquipmentValue(targetRow)) {
      setPendingRemoveIdx(idx);
      return;
    }
    setRows((prev) => prev.filter((_, i) => i !== idx));
  };

  const confirmRemoveRow = () => {
    if (pendingRemoveIdx === null) return;
    setRows((prev) => prev.filter((_, i) => i !== pendingRemoveIdx));
    setPendingRemoveIdx(null);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (isReadOnly || isSubmitting || !hasChanges) return;

    for (let i = 0; i < rows.length; i += 1) {
      if (!rows[i].equipment_name.trim()) {
        setError(`Equipment #${i + 1} must have a name.`);
        return;
      }
      const q = Number(rows[i].quantity);
      if (!Number.isInteger(q) || q < 1) {
        setError(`Equipment #${i + 1} quantity must be at least 1.`);
        return;
      }
    }

    setError("");
    try {
      await onSave({
        equipment_requirements: rows.map((row, idx) => ({
          equipment_type: row.equipment_type,
          equipment_name: row.equipment_name.trim(),
          quantity: Number(row.quantity),
          notes: row.notes.trim(),
          sort_order: (idx + 1) * 10,
        })),
      });
    } catch (err) {
      setError(extractApiErrorMessage(err, "Unable to save equipment."));
    }
  };

  const pendingEquipment =
    pendingRemoveIdx !== null ? rows[pendingRemoveIdx] : null;
  const pendingEquipmentLabel =
    pendingEquipment?.equipment_name?.trim() ||
    (pendingRemoveIdx !== null ? `Item #${pendingRemoveIdx + 1}` : "");

  return (
    <>
      <ModalShell
        title={`Equipment Requirements — Day ${dayNumber}`}
        subtitle="Manage camera, lens, lighting, sound, and special gear requirements."
        isSubmitting={isSubmitting}
        isReadOnly={isReadOnly}
        hasChanges={hasChanges}
        isOverlayOpen={pendingRemoveIdx !== null}
        error={error}
        onClose={onClose}
        onSave={handleSubmit}
        saveLabel="Save Equipment"
      >
      {rows.length === 0 ? (
        <p className="rounded-xl border border-dashed border-border p-6 text-center text-sm text-muted-foreground">
          No equipment requirements added yet.
        </p>
      ) : (
        <div className="space-y-3">
          {rows.map((row, idx) => (
            <div
              key={idx}
              className="rounded-xl border border-slate-200 bg-slate-50/60 p-4 dark:border-slate-800 dark:bg-slate-900/40"
            >
              <div className="mb-2.5 flex items-center justify-between">
                <span className="text-xs font-semibold uppercase tracking-wide text-blue-600 dark:text-blue-400">
                  Item #{idx + 1}
                </span>
                {!isReadOnly && (
                  <button
                    type="button"
                    onClick={() => removeRow(idx)}
                    className="inline-flex items-center gap-1 text-xs font-medium text-destructive hover:underline"
                  >
                    <Trash2 size={13} />
                    Remove
                  </button>
                )}
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
                <div>
                  <label className="block text-xs font-medium text-foreground">
                    Type
                  </label>
                  <select
                    disabled={isReadOnly || isSubmitting}
                    value={row.equipment_type}
                    onChange={(e) =>
                      updateRow(idx, "equipment_type", e.target.value)
                    }
                    className={inputCls}
                  >
                    {EQUIPMENT_TYPE_OPTIONS.map((o) => (
                      <option key={o.value} value={o.value}>
                        {o.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="sm:col-span-2">
                  <label className="block text-xs font-medium text-foreground">
                    Equipment Name <span className="text-destructive">*</span>
                  </label>
                  <input
                    type="text"
                    maxLength={200}
                    disabled={isReadOnly || isSubmitting}
                    value={row.equipment_name}
                    onChange={(e) =>
                      updateRow(idx, "equipment_name", e.target.value)
                    }
                    placeholder="e.g., ARRI Alexa 35"
                    className={inputCls}
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-foreground">
                    Qty
                  </label>
                  <input
                    type="number"
                    min={1}
                    disabled={isReadOnly || isSubmitting}
                    value={row.quantity}
                    onChange={(e) => updateRow(idx, "quantity", e.target.value)}
                    className={inputCls}
                  />
                </div>
              </div>

              <div className="mt-3">
                <label className="block text-xs font-medium text-foreground">
                  Notes
                </label>
                <input
                  type="text"
                  maxLength={255}
                  disabled={isReadOnly || isSubmitting}
                  value={row.notes}
                  onChange={(e) => updateRow(idx, "notes", e.target.value)}
                  className={inputCls}
                />
              </div>
            </div>
          ))}
        </div>
      )}

      {!isReadOnly && (
        <AddRowButton
          label="Add Equipment"
          disabled={isSubmitting || !canAddRow}
          disabledTitle="Enter an equipment name before adding another item"
          onClick={addRow}
        />
      )}
    </ModalShell>

      <RemoveRowConfirmModal
        isOpen={pendingRemoveIdx !== null}
        title={`Remove ${pendingEquipmentLabel}?`}
        subtitle={`Remove from Day ${dayNumber}`}
        description={`Are you sure you want to remove "${pendingEquipmentLabel}"? Changes will apply when you click Save Equipment.`}
        confirmLabel="Remove Item"
        onConfirm={confirmRemoveRow}
        onCancel={() => setPendingRemoveIdx(null)}
      />
    </>
  );
}

export function CallSheetEditorModal({ isOpen, ...props }) {
  if (!isOpen) return null;
  return (
    <CallSheetEditorInner
      key={`cs-${props.dayNumber}-${props.initialCallSheet?.updated_at || ""}`}
      {...props}
    />
  );
}

export function ScenesEditorModal({ isOpen, ...props }) {
  if (!isOpen) return null;
  return (
    <ScenesEditorInner
      key={`sc-${props.dayNumber}-${props.version || 0}`}
      {...props}
    />
  );
}

export function ArtistsEditorModal({ isOpen, ...props }) {
  if (!isOpen) return null;
  return (
    <ArtistsEditorInner
      key={`ar-${props.dayNumber}-${props.version || 0}`}
      {...props}
    />
  );
}

export function LocationsEditorModal({ isOpen, ...props }) {
  if (!isOpen) return null;
  return (
    <LocationsEditorInner
      key={`lo-${props.dayNumber}-${props.version || 0}`}
      {...props}
    />
  );
}

export function EquipmentEditorModal({ isOpen, ...props }) {
  if (!isOpen) return null;
  return (
    <EquipmentEditorInner
      key={`eq-${props.dayNumber}-${props.version || 0}`}
      {...props}
    />
  );
}