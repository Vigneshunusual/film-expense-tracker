import { useEffect, useRef, useState } from "react";
import { ImagePlus, Loader2, RotateCcw, Upload, X } from "lucide-react";

import { getMediaUrl } from "../../services/api";
import ConfirmDialog from "./shared/ConfirmDialog";

const MAX_BUDGET_INTEGER_DIGITS = 12;
const MAX_BUDGET_VALUE = 999999999999.99;

const CONFIRM_DIALOG_CONTENT = {
  "remove-poster": {
    title: "Remove production poster?",
    description:
      "The current poster will be deleted once you click Save Changes.",
    confirmLabel: "Remove Poster",
    variant: "danger",
  },
  "replace-poster": {
    title: "Replace current poster?",
    description:
      "The selected image will replace the current production poster.",
    confirmLabel: "Replace Poster",
    variant: "default",
  },
  "discard-changes": {
    title: "Discard unsaved changes?",
    description:
      "You have unsaved edits on this production. Closing now will discard them.",
    confirmLabel: "Discard Changes",
    variant: "danger",
  },
};

function capitalizeFirstLetter(value) {
  if (!value) {
    return "";
  }

  return value.replace(
    /^(\s*)([a-z])/,
    (_, leadingSpaces, firstChar) =>
      `${leadingSpaces}${firstChar.toUpperCase()}`
  );
}

// Capitalizes the first letter of the string and the first letter
// after every comma (e.g. "vijay, trisha" → "Vijay, Trisha").
function capitalizeCommaItems(value) {
  if (!value) {
    return "";
  }

  return value.replace(
    /(^|,\s*)(\s*[a-z])/g,
    (_, separator, charSegment) =>
      `${separator}${capitalizeFirstLetter(charSegment)}`
  );
}

function countWords(text) {
  const trimmed = (text || "").trim();

  if (!trimmed) {
    return 0;
  }

  return trimmed.split(/\s+/).length;
}

function autoResize(element) {
  if (!element) {
    return;
  }

  element.style.height = "auto";
  element.style.height = `${element.scrollHeight}px`;
}

function parseBudgetInput(rawValue) {
  const trimmed = String(rawValue ?? "").trim();

  if (!trimmed) {
    return { isEmpty: true, isValid: true, normalized: "", numeric: null };
  }

  const cleaned = trimmed.replace(/[₹,\s]/g, "").toLowerCase();

  if (cleaned.startsWith("-")) {
    return {
      isEmpty: false,
      isValid: false,
      error: "Total budget cannot be negative.",
    };
  }

  const match = cleaned.match(
    /^(\d+(?:\.\d+)?)(cr|crore|crores|l|lac|lacs|lakh|lakhs|k)?$/
  );

  if (!match) {
    return {
      isEmpty: false,
      isValid: false,
      error: "Enter a valid amount (e.g., 1000000, 50L, or 1.5cr).",
    };
  }

  const baseNumber = Number(match[1]);
  const unit = match[2] || "";

  if (!Number.isFinite(baseNumber)) {
    return {
      isEmpty: false,
      isValid: false,
      error: "Please enter a valid budget amount.",
    };
  }

  let multiplier = 1;
  if (unit.startsWith("cr")) {
    multiplier = 10000000;
  } else if (unit.startsWith("l")) {
    multiplier = 100000;
  } else if (unit === "k") {
    multiplier = 1000;
  }

  const rawResult = baseNumber * multiplier;
  const rounded = Math.round(rawResult * 100) / 100;

  if (rounded > MAX_BUDGET_VALUE) {
    return {
      isEmpty: false,
      isValid: false,
      error: `Budget cannot exceed ${MAX_BUDGET_INTEGER_DIGITS} digits (max ₹99,999 Crores).`,
    };
  }

  // Enforce max 2 decimal places when entered as plain digits without unit multiplier
  if (!unit && match[1].includes(".")) {
    const decimalPart = match[1].split(".")[1] || "";
    if (decimalPart.length > 2) {
      return {
        isEmpty: false,
        isValid: false,
        error: "Total budget can have at most 2 decimal places.",
      };
    }
  }

  const normalized = Number.isInteger(rounded)
    ? String(rounded)
    : rounded.toFixed(2).replace(/0+$/, "").replace(/\.$/, "");

  return {
    isEmpty: false,
    isValid: true,
    normalized,
    numeric: rounded,
  };
}

function formatIndianBudgetHint(numericValue) {
  if (numericValue === null || numericValue === undefined) {
    return "";
  }

  const formattedInr = numericValue.toLocaleString("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  });

  if (numericValue >= 10000000) {
    const crores = numericValue / 10000000;
    const label = Number.isInteger(crores)
      ? crores.toLocaleString("en-IN")
      : crores.toFixed(2).replace(/\.?0+$/, "");
    const unit = Number(label) === 1 ? "Crore" : "Crores";
    return `(${formattedInr} — ${label} ${unit})`;
  }

  if (numericValue >= 100000) {
    const lakhs = numericValue / 100000;
    const label = Number.isInteger(lakhs)
      ? lakhs.toLocaleString("en-IN")
      : lakhs.toFixed(2).replace(/\.?0+$/, "");
    const unit = Number(label) === 1 ? "Lakh" : "Lakhs";
    return `(${formattedInr} — ${label} ${unit})`;
  }

  if (numericValue >= 1000) {
    const thousands = numericValue / 1000;
    const label = Number.isInteger(thousands)
      ? thousands.toLocaleString("en-IN")
      : thousands.toFixed(2).replace(/\.?0+$/, "");
    return `(${formattedInr} — ${label} Thousand)`;
  }

  return `(${formattedInr})`;
}

function buildInitialForm(production) {
  const rawBudget = production?.total_budget;
  const formattedBudget =
    rawBudget === null || rawBudget === undefined || rawBudget === ""
      ? ""
      : String(rawBudget).replace(/\.00$/, "");

  return {
    name: production?.name || "",
    code: production?.code || "",
    start_date: production?.start_date || "",
    end_date: production?.end_date || "",
    director_name: production?.director_name || "",
    producer_name: production?.producer_name || "",
    cast: production?.cast || "",
    crew: production?.crew || "",
    total_budget: formattedBudget,
    description: production?.description || "",
  };
}

function hasFormChanged(formData, initialForm, poster, removePoster) {
  if (poster || removePoster) {
    return true;
  }

  if (
    capitalizeFirstLetter(formData.name.trim()) !==
      capitalizeFirstLetter(initialForm.name.trim()) ||
    formData.code.trim().toUpperCase() !==
      initialForm.code.trim().toUpperCase() ||
    formData.start_date !== initialForm.start_date ||
    formData.end_date !== initialForm.end_date ||
    formData.director_name.trim() !== initialForm.director_name.trim() ||
    formData.producer_name.trim() !== initialForm.producer_name.trim() ||
    formData.cast.trim() !== initialForm.cast.trim() ||
    formData.crew.trim() !== initialForm.crew.trim() ||
    formData.description.trim() !== initialForm.description.trim()
  ) {
    return true;
  }

  const currentBudgetParsed = parseBudgetInput(formData.total_budget);
  const initialBudgetParsed = parseBudgetInput(initialForm.total_budget);

  if (currentBudgetParsed.isValid && initialBudgetParsed.isValid) {
    return currentBudgetParsed.numeric !== initialBudgetParsed.numeric;
  }

  return formData.total_budget.trim() !== initialForm.total_budget.trim();
}

function EditProductionDialog({
  onClose,
  onSubmit,
  production,
  submitting,
  error,
  fieldErrors = {},
}) {
  const originalPosterUrl = getMediaUrl(production.poster);
  const initialForm = buildInitialForm(production);

  const [formData, setFormData] = useState(() =>
    buildInitialForm(production)
  );
  const [poster, setPoster] = useState(null);
  const [posterPreview, setPosterPreview] = useState(originalPosterUrl);
  const [removePoster, setRemovePoster] = useState(false);

  const [formError, setFormError] = useState("");
  const [localFieldErrors, setLocalFieldErrors] = useState({});

  const [confirmState, setConfirmState] = useState({
    type: null,
    pendingFile: null,
  });

  const directorRef = useRef(null);
  const producerRef = useRef(null);
  const castRef = useRef(null);
  const crewRef = useRef(null);
  const descriptionRef = useRef(null);
  const previewUrlRef = useRef("");

  const hasChanges = hasFormChanged(
    formData,
    initialForm,
    poster,
    removePoster
  );

  useEffect(() => {
    const frame = requestAnimationFrame(() => {
      autoResize(directorRef.current);
      autoResize(producerRef.current);
      autoResize(castRef.current);
      autoResize(crewRef.current);
      autoResize(descriptionRef.current);
    });

    return () => cancelAnimationFrame(frame);
  }, [formData]);

  useEffect(() => {
    return () => {
      if (previewUrlRef.current) {
        URL.revokeObjectURL(previewUrlRef.current);
        previewUrlRef.current = "";
      }
    };
  }, []);

  useEffect(() => {
    function handleEscape(event) {
      if (confirmState.type || submitting) {
        return;
      }

      if (event.key === "Escape") {
        if (hasChanges) {
          setConfirmState({ type: "discard-changes", pendingFile: null });
        } else {
          onClose();
        }
      }
    }

    window.addEventListener("keydown", handleEscape);
    return () => window.removeEventListener("keydown", handleEscape);
  }, [confirmState.type, hasChanges, submitting, onClose]);

  const mergedFieldErrors = {
    ...fieldErrors,
    ...localFieldErrors,
  };

  function clearFieldError(name) {
    setLocalFieldErrors((previous) => {
      if (!previous[name]) {
        return previous;
      }

      const next = { ...previous };
      delete next[name];
      return next;
    });
  }

  function handleChange(event) {
    const { name, value } = event.target;

    let nextValue = value;
    if (name === "name") {
      nextValue = capitalizeFirstLetter(value);
    } else if (name === "code") {
      nextValue = value.toUpperCase();
    }

    setFormData((previous) => ({
      ...previous,
      [name]: nextValue,
    }));

    setFormError("");
    clearFieldError(name);
  }

  function handleBudgetBlur() {
    const parsed = parseBudgetInput(formData.total_budget);

    if (parsed.isValid && !parsed.isEmpty && parsed.normalized) {
      setFormData((previous) => ({
        ...previous,
        total_budget: parsed.normalized,
      }));
    }
  }

  function handleAutoResizeChange(event) {
    const { name, value } = event.target;
    const nextValue = capitalizeCommaItems(value);

    setFormData((previous) => ({
      ...previous,
      [name]: nextValue,
    }));

    autoResize(event.target);
    setFormError("");
    clearFieldError(name);
  }

  function handleDescriptionChange(event) {
    const value = capitalizeFirstLetter(event.target.value);

    setFormData((previous) => ({
      ...previous,
      description: value,
    }));

    autoResize(event.target);
    setFormError("");
    clearFieldError("description");
  }

  function applySelectedPoster(file) {
    if (previewUrlRef.current) {
      URL.revokeObjectURL(previewUrlRef.current);
      previewUrlRef.current = "";
    }

    const objectUrl = URL.createObjectURL(file);
    previewUrlRef.current = objectUrl;

    setPoster(file);
    setPosterPreview(objectUrl);
    setRemovePoster(false);
    setFormError("");
    clearFieldError("poster");
  }

  function handlePosterChange(event) {
    const file = event.target.files?.[0];
    event.target.value = "";

    if (!file) {
      return;
    }

    if (!file.type.startsWith("image/")) {
      setFormError("Please select a valid image file (PNG, JPG, or WEBP).");
      return;
    }

    if (file.size > 5 * 1024 * 1024) {
      setFormError("Poster image size must be 5 MB or smaller.");
      return;
    }

    if (posterPreview) {
      setConfirmState({
        type: "replace-poster",
        pendingFile: file,
      });
      return;
    }

    applySelectedPoster(file);
  }

  function handleRequestRemovePoster() {
    setConfirmState({
      type: "remove-poster",
      pendingFile: null,
    });
  }

  function handleConfirmDialogAction() {
    if (confirmState.type === "discard-changes") {
      setConfirmState({ type: null, pendingFile: null });
      onClose();
      return;
    }

    if (confirmState.type === "replace-poster" && confirmState.pendingFile) {
      applySelectedPoster(confirmState.pendingFile);
    } else if (confirmState.type === "remove-poster") {
      if (previewUrlRef.current) {
        URL.revokeObjectURL(previewUrlRef.current);
        previewUrlRef.current = "";
      }

      setPoster(null);
      setPosterPreview("");
      setRemovePoster(Boolean(originalPosterUrl));
      setFormError("");
      clearFieldError("poster");
    }

    setConfirmState({ type: null, pendingFile: null });
  }

  function handleUndoRemovePoster() {
    if (previewUrlRef.current) {
      URL.revokeObjectURL(previewUrlRef.current);
      previewUrlRef.current = "";
    }

    setPoster(null);
    setPosterPreview(originalPosterUrl);
    setRemovePoster(false);
    setFormError("");
  }

  function handleRequestCloseByDismiss() {
    if (submitting || confirmState.type) {
      return;
    }

    if (hasChanges) {
      setConfirmState({ type: "discard-changes", pendingFile: null });
      return;
    }

    onClose();
  }

  async function handleSubmit(event) {
    event.preventDefault();

    if (!hasChanges || submitting) {
      return;
    }

    const validationErrors = {};
    const trimmedName = capitalizeFirstLetter(formData.name.trim());
    const trimmedCode = formData.code.trim().toUpperCase();
    const descriptionWords = countWords(formData.description);
    const parsedBudget = parseBudgetInput(formData.total_budget);

    if (!trimmedName) {
      validationErrors.name = "Production name is required.";
    }

    if (!trimmedCode) {
      validationErrors.code = "Production code is required.";
    }

    if (!formData.start_date) {
      validationErrors.start_date = "Start date is required.";
    }

    if (
      formData.start_date &&
      formData.end_date &&
      formData.end_date < formData.start_date
    ) {
      validationErrors.end_date =
        "End date cannot be earlier than start date.";
    }

    if (!parsedBudget.isValid) {
      validationErrors.total_budget = parsedBudget.error;
    }

    if (descriptionWords > 100) {
      validationErrors.description = "Description cannot exceed 100 words.";
    }

    if (Object.keys(validationErrors).length > 0) {
      setLocalFieldErrors(validationErrors);
      setFormError(Object.values(validationErrors)[0]);
      return;
    }

    setLocalFieldErrors({});
    setFormError("");

    const data = new FormData();

    data.append("name", trimmedName);
    data.append("code", trimmedCode);
    data.append("start_date", formData.start_date);
    data.append("end_date", formData.end_date || "");
    data.append("director_name", capitalizeCommaItems(formData.director_name.trim()));
    data.append("producer_name", capitalizeCommaItems(formData.producer_name.trim()));
    data.append("cast", capitalizeCommaItems(formData.cast.trim()));
    data.append("crew", capitalizeCommaItems(formData.crew.trim()));
    data.append("total_budget", parsedBudget.normalized);
    data.append("description", capitalizeFirstLetter(formData.description.trim()));

    if (poster) {
      data.append("poster", poster);
      data.append("remove_poster", "false");
    } else if (removePoster) {
      data.append("remove_poster", "true");
    }

    await onSubmit(data);
  }

  const displayError = formError || error;
  const wordCount = countWords(formData.description);
  const isOverWordLimit = wordCount > 100;
  const budgetParsed = parseBudgetInput(formData.total_budget);
  const budgetBracketHint =
    budgetParsed.isValid && !budgetParsed.isEmpty
      ? formatIndianBudgetHint(budgetParsed.numeric)
      : "";

  let posterStatusText = "No poster uploaded yet.";
  if (poster) {
    posterStatusText = `Selected: ${poster.name} (will upload on save).`;
  } else if (removePoster) {
    posterStatusText = "Current poster will be removed when you save.";
  } else if (posterPreview) {
    posterStatusText = "Current poster is active.";
  }

  const dialogContent = CONFIRM_DIALOG_CONTENT[confirmState.type] || null;

  return (
    <>
      <div
        className="production-modal-overlay"
        onMouseDown={(event) => {
          if (event.target === event.currentTarget) {
            handleRequestCloseByDismiss();
          }
        }}
      >
        <div
          className="production-modal"
          role="dialog"
          aria-modal="true"
          aria-labelledby="edit-production-title"
        >
          <div className="production-modal-header">
            <div>
              <h2 id="edit-production-title">Edit Production</h2>
              <p>Update profile, credits, budget, and poster details.</p>
            </div>

            <button
              type="button"
              className="production-modal-close"
              onClick={onClose}
              disabled={submitting}
              aria-label="Close modal"
            >
              <X size={18} />
            </button>
          </div>

          <form
            className="production-modal-form edit-production-form"
            onSubmit={handleSubmit}
            noValidate
          >
            {displayError && (
              <div role="alert" className="production-modal-error">
                {displayError}
              </div>
            )}

            {/* POSTER SECTION (SAAS PREVIEW + CONTROLS) */}
            <div className="edit-production-poster-section">
              <label>Production Poster</label>

              <div className="edit-production-poster-row">
                <div className="edit-production-poster-preview">
                  {posterPreview ? (
                    <>
                      <img
                        src={posterPreview}
                        alt="Production poster preview"
                      />

                      <button
                        type="button"
                        className="edit-poster-remove-button"
                        onClick={handleRequestRemovePoster}
                        disabled={submitting}
                        title="Remove poster"
                        aria-label="Remove poster"
                      >
                        <X size={15} />
                      </button>
                    </>
                  ) : (
                    <div className="edit-poster-placeholder">
                      <ImagePlus size={26} aria-hidden="true" />
                      <span>
                        {removePoster ? "Marked for removal" : "No poster"}
                      </span>
                    </div>
                  )}
                </div>

                <div className="edit-poster-controls">
                  <p className="text-xs font-medium text-foreground">
                    {posterStatusText}
                  </p>

                  <p className="text-xs text-muted-foreground">
                    Recommended 3:4 portrait image (PNG, JPG, WEBP up to 5 MB).
                  </p>

                  <div className="mt-1 flex flex-wrap items-center gap-2">
                    <label className="production-button production-button-secondary edit-poster-change-button">
                      <Upload size={14} aria-hidden="true" />
                      <span>
                        {posterPreview ? "Replace Poster" : "Upload Poster"}
                      </span>

                      <input
                        type="file"
                        accept="image/*"
                        hidden
                        disabled={submitting}
                        onChange={handlePosterChange}
                      />
                    </label>

                    {removePoster && originalPosterUrl && !poster && (
                      <button
                        type="button"
                        className="production-button production-button-secondary"
                        onClick={handleUndoRemovePoster}
                        disabled={submitting}
                      >
                        <RotateCcw size={14} aria-hidden="true" />
                        <span>Undo Remove</span>
                      </button>
                    )}
                  </div>

                  {mergedFieldErrors.poster && (
                    <span className="text-xs text-destructive">
                      {mergedFieldErrors.poster}
                    </span>
                  )}
                </div>
              </div>
            </div>

            {/* NAME & CODE */}
            <div className="production-form-row">
              <div className="production-form-group">
                <label htmlFor="edit-production-name">
                  Production Name *
                </label>

                <input
                  id="edit-production-name"
                  type="text"
                  name="name"
                  value={formData.name}
                  onChange={handleChange}
                  maxLength={255}
                  required
                  disabled={submitting}
                  placeholder="Enter production name"
                  aria-invalid={Boolean(mergedFieldErrors.name)}
                />

                {mergedFieldErrors.name && (
                  <span className="mt-1.5 block text-xs text-destructive">
                    {mergedFieldErrors.name}
                  </span>
                )}
              </div>

              <div className="production-form-group">
                <label htmlFor="edit-production-code">
                  Production Code *
                </label>

                <input
                  id="edit-production-code"
                  type="text"
                  name="code"
                  value={formData.code}
                  onChange={handleChange}
                  maxLength={50}
                  required
                  disabled={submitting}
                  placeholder="Enter production code"
                  aria-invalid={Boolean(mergedFieldErrors.code)}
                />

                {mergedFieldErrors.code ? (
                  <span className="mt-1.5 block text-xs text-destructive">
                    {mergedFieldErrors.code}
                  </span>
                ) : (
                  <span className="production-form-hint">
                    Unique within your organization.
                  </span>
                )}
              </div>
            </div>

            {/* DATES */}
            <div className="production-form-row">
              <div className="production-form-group">
                <label htmlFor="edit-production-start">Start Date *</label>

                <input
                  id="edit-production-start"
                  type="date"
                  name="start_date"
                  value={formData.start_date}
                  onChange={handleChange}
                  required
                  disabled={submitting}
                  aria-invalid={Boolean(mergedFieldErrors.start_date)}
                />

                {mergedFieldErrors.start_date && (
                  <span className="mt-1.5 block text-xs text-destructive">
                    {mergedFieldErrors.start_date}
                  </span>
                )}
              </div>

              <div className="production-form-group">
                <label htmlFor="edit-production-end">
                  Expected End Date{" "}
                  <span className="font-normal text-muted-foreground">
                    (optional)
                  </span>
                </label>

                <input
                  id="edit-production-end"
                  type="date"
                  name="end_date"
                  value={formData.end_date}
                  min={formData.start_date || undefined}
                  onChange={handleChange}
                  disabled={submitting}
                  aria-invalid={Boolean(mergedFieldErrors.end_date)}
                />

                {mergedFieldErrors.end_date && (
                  <span className="mt-1.5 block text-xs text-destructive">
                    {mergedFieldErrors.end_date}
                  </span>
                )}
              </div>
            </div>

            {/* DIRECTOR & PRODUCER */}
            <div className="production-form-row">
              <div className="production-form-group">
                <label htmlFor="edit-production-director">Director</label>

                <textarea
                  ref={directorRef}
                  id="edit-production-director"
                  name="director_name"
                  value={formData.director_name}
                  onChange={handleAutoResizeChange}
                  rows={1}
                  maxLength={150}
                  disabled={submitting}
                  placeholder="Example: Lokesh Kanagaraj"
                  className="production-auto-textarea"
                />
              </div>

              <div className="production-form-group">
                <label htmlFor="edit-production-producer">Producer</label>

                <textarea
                  ref={producerRef}
                  id="edit-production-producer"
                  name="producer_name"
                  value={formData.producer_name}
                  onChange={handleAutoResizeChange}
                  rows={1}
                  maxLength={150}
                  disabled={submitting}
                  placeholder="Example: Vignesh"
                  className="production-auto-textarea"
                />
              </div>
            </div>

            {/* CAST (LEFT) & CREW (RIGHT) WITH AUTO-RESIZE */}
            <div className="production-form-row items-start">
              <div className="production-form-group">
                <label htmlFor="edit-production-cast">Cast</label>

                <textarea
                  ref={castRef}
                  id="edit-production-cast"
                  name="cast"
                  value={formData.cast}
                  onChange={handleAutoResizeChange}
                  rows={2}
                  disabled={submitting}
                  placeholder="Example: Vijay, Andrea, Trisha"
                  className="production-auto-textarea"
                />

                <span className="production-form-hint">
                  Comma-separated names. Expands automatically.
                </span>
              </div>

              <div className="production-form-group">
                <label htmlFor="edit-production-crew">Crew</label>

                <textarea
                  ref={crewRef}
                  id="edit-production-crew"
                  name="crew"
                  value={formData.crew}
                  onChange={handleAutoResizeChange}
                  rows={2}
                  disabled={submitting}
                  placeholder="Example: Anirudh, Manoj Paramahamsa"
                  className="production-auto-textarea"
                />

                <span className="production-form-hint">
                  Comma-separated names. Expands automatically.
                </span>
              </div>
            </div>

            {/* TOTAL BUDGET WITH LAKHS / CRORES CALCULATOR */}
            <div className="production-form-group">
              <label htmlFor="edit-production-budget">
                Total Production Budget (₹){" "}
                {budgetBracketHint && (
                  <span className="ml-1.5 font-medium text-emerald-600 dark:text-emerald-400">
                    {budgetBracketHint}
                  </span>
                )}
              </label>

              <input
                id="edit-production-budget"
                type="text"
                inputMode="decimal"
                name="total_budget"
                value={formData.total_budget}
                onChange={handleChange}
                onBlur={handleBudgetBlur}
                maxLength={24}
                disabled={submitting}
                placeholder="Example: 10000000 or 1cr or 50L"
                aria-invalid={Boolean(
                  mergedFieldErrors.total_budget || !budgetParsed.isValid
                )}
              />

              {mergedFieldErrors.total_budget ? (
                <span className="mt-1.5 block text-xs text-destructive">
                  {mergedFieldErrors.total_budget}
                </span>
              ) : !budgetParsed.isValid ? (
                <span className="mt-1.5 block text-xs text-destructive">
                  {budgetParsed.error}
                </span>
              ) : (
                <span className="production-form-hint">
                  Enter rupees (e.g. 1000000) or shorthand (e.g. 50L, 1cr). Max{" "}
                  {MAX_BUDGET_INTEGER_DIGITS} digits.
                </span>
              )}
            </div>

            {/* DESCRIPTION */}
            <div className="production-form-group">
              <label htmlFor="edit-production-description">Description</label>

              <textarea
                ref={descriptionRef}
                id="edit-production-description"
                name="description"
                value={formData.description}
                onChange={handleDescriptionChange}
                rows={2}
                maxLength={1000}
                disabled={submitting}
                placeholder="Example: An action thriller film."
                className="production-auto-textarea"
                aria-invalid={Boolean(
                  mergedFieldErrors.description || isOverWordLimit
                )}
              />

              <span
                className={`production-form-hint ${
                  isOverWordLimit ? "text-destructive!" : ""
                }`.trim()}
              >
                {wordCount} / 100 words
              </span>

              {mergedFieldErrors.description && (
                <span className="mt-1 block text-xs text-destructive">
                  {mergedFieldErrors.description}
                </span>
              )}
            </div>

            {/* ACTIONS */}
            <div className="production-modal-actions">
              <button
                type="button"
                className="production-button production-button-secondary"
                onClick={onClose}
                disabled={submitting}
              >
                Cancel
              </button>

              <button
                type="submit"
                className="production-button production-button-primary"
                disabled={submitting || !hasChanges}
                title={
                  !hasChanges
                    ? "Make at least one change to save"
                    : undefined
                }
              >
                {submitting && (
                  <Loader2 size={15} className="animate-spin" />
                )}
                <span>{submitting ? "Saving..." : "Save Changes"}</span>
              </button>
            </div>
          </form>
        </div>
      </div>

      <ConfirmDialog
        isOpen={Boolean(dialogContent)}
        title={dialogContent?.title || ""}
        description={dialogContent?.description || ""}
        confirmLabel={dialogContent?.confirmLabel || "Confirm"}
        variant={dialogContent?.variant || "default"}
        onConfirm={handleConfirmDialogAction}
        onCancel={() =>
          setConfirmState({ type: null, pendingFile: null })
        }
      />
    </>
  );
}

export default function EditProductionModal({ isOpen, production, ...props }) {
  if (!isOpen || !production) {
    return null;
  }

  return (
    <EditProductionDialog
      key={`${production.id}-${production.updated_at || ""}`}
      production={production}
      {...props}
    />
  );
}