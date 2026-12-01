import { useEffect, useState } from "react";
import { X, ImagePlus } from "lucide-react";

function getPosterUrl(poster) {
  if (!poster) return "";

  if (poster.startsWith("http")) {
    return poster;
  }

  return `http://localhost:8000${
    poster.startsWith("/") ? "" : "/"
  }${poster}`;
}

function countWords(text) {
  const trimmed = text.trim();

  if (!trimmed) return 0;

  return trimmed.split(/\s+/).length;
}

export default function EditProductionModal({
  isOpen,
  onClose,
  onSubmit,
  production,
  submitting,
  error,
}) {
  const [formData, setFormData] = useState({
    name: "",
    code: "",
    start_date: "",
    end_date: "",
    director_name: "",
    producer_name: "",
    total_budget: "",
    description: "",
  });

  const [poster, setPoster] = useState(null);
  const [posterPreview, setPosterPreview] = useState("");

  const [formError, setFormError] = useState("");

  // =========================================
  // INITIALIZE FORM
  // =========================================

  useEffect(() => {
    if (isOpen && production) {
      setFormData({
        name: production.name || "",
        code: production.code || "",
        start_date: production.start_date || "",
        end_date: production.end_date || "",
        director_name: production.director_name || "",
        producer_name: production.producer_name || "",
        total_budget: production.total_budget ?? "",
        description: production.description || "",
      });

      setPoster(null);
      setPosterPreview(getPosterUrl(production.poster));

      setFormError("");
    }
  }, [isOpen, production]);

  // =========================================
  // CLEAN UP PREVIEW URL
  // =========================================

  useEffect(() => {
    return () => {
      if (posterPreview.startsWith("blob:")) {
        URL.revokeObjectURL(posterPreview);
      }
    };
  }, [posterPreview]);

  // =========================================
  // ESCAPE KEY
  // =========================================

  useEffect(() => {
    if (!isOpen) return;

    function handleEscape(event) {
      if (event.key === "Escape" && !submitting) {
        onClose();
      }
    }

    window.addEventListener("keydown", handleEscape);

    return () => {
      window.removeEventListener("keydown", handleEscape);
    };
  }, [isOpen, submitting, onClose]);

  if (!isOpen || !production) {
    return null;
  }

  // =========================================
  // FORM CHANGE
  // =========================================

  function handleChange(event) {
    const { name, value } = event.target;

    setFormData((previous) => ({
      ...previous,
      [name]: value,
    }));

    setFormError("");
  }

  // =========================================
  // DESCRIPTION - MAXIMUM 100 WORDS
  // =========================================

  function handleDescriptionChange(event) {
    const value = event.target.value;

    if (countWords(value) > 100) {
      setFormError("Description cannot exceed 100 words.");
      return;
    }

    setFormData((previous) => ({
      ...previous,
      description: value,
    }));

    setFormError("");
  }

  // =========================================
  // CHANGE POSTER
  // =========================================

  function handlePosterChange(event) {
    const file = event.target.files?.[0];

    // Allow selecting the same file again later.
    event.target.value = "";

    if (!file) return;

    if (!file.type.startsWith("image/")) {
      setFormError("Please select a valid image.");
      return;
    }

    if (file.size > 5 * 1024 * 1024) {
      setFormError("Poster image must be 5 MB or smaller.");
      return;
    }

    // Confirm replacement when a poster already exists.
    if (posterPreview) {
      const confirmed = window.confirm(
        "Do you want to replace the current production poster?"
      );

      if (!confirmed) return;
    }

    if (posterPreview.startsWith("blob:")) {
      URL.revokeObjectURL(posterPreview);
    }

    setPoster(file);

    setPosterPreview(URL.createObjectURL(file));

    setFormError("");
  }

  // =========================================
  // SUBMIT FORM
  // =========================================

  async function handleSubmit(event) {
    event.preventDefault();

    setFormError("");

    if (!formData.name.trim()) {
      setFormError("Production name is required.");
      return;
    }

    if (!formData.code.trim()) {
      setFormError("Production code is required.");
      return;
    }

    if (
      formData.start_date &&
      formData.end_date &&
      formData.end_date < formData.start_date
    ) {
      setFormError(
        "End date cannot be earlier than start date."
      );
      return;
    }

    if (countWords(formData.description) > 100) {
      setFormError(
        "Description cannot exceed 100 words."
      );
      return;
    }

    if (
      formData.total_budget !== "" &&
      Number(formData.total_budget) < 0
    ) {
      setFormError(
        "Total budget cannot be negative."
      );
      return;
    }

    const data = new FormData();

    data.append("name", formData.name.trim());

    data.append(
      "code",
      formData.code.trim().toUpperCase()
    );

    data.append(
      "start_date",
      formData.start_date || ""
    );

    data.append(
      "end_date",
      formData.end_date || ""
    );

    data.append(
      "director_name",
      formData.director_name.trim()
    );

    data.append(
      "producer_name",
      formData.producer_name.trim()
    );

    data.append(
      "total_budget",
      formData.total_budget
    );

    data.append(
      "description",
      formData.description.trim()
    );

    // Only send a poster when a replacement is selected.
    // If no new poster is selected, the existing poster stays.
    if (poster) {
      data.append("poster", poster);
    }

    await onSubmit(data);
  }

  // =========================================
  // UI
  // =========================================

  return (
    <div
      className="production-modal-overlay"
      onMouseDown={(event) => {
        if (
          event.target === event.currentTarget &&
          !submitting
        ) {
          onClose();
        }
      }}
    >
      <div
        className="production-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="edit-production-title"
      >

        {/* HEADER */}

        <div className="production-modal-header">
          <div>
            <h2 id="edit-production-title">
              Edit Production
            </h2>

            <p>
              Update your production information.
            </p>
          </div>

          <button
            type="button"
            className="production-modal-close"
            onClick={onClose}
            disabled={submitting}
            aria-label="Close modal"
          >
            <X size={19} />
          </button>
        </div>

        {/* FORM */}

        <form
          className="production-modal-form edit-production-form"
          onSubmit={handleSubmit}
        >

          {(formError || error) && (
            <div className="production-modal-error">
              {formError || error}
            </div>
          )}

          {/* POSTER */}

          <div className="edit-production-poster-section">

            <label>Production Poster</label>

            <div className="edit-production-poster-preview">
              {posterPreview ? (
                <img
                  src={posterPreview}
                  alt="Production poster preview"
                />
              ) : (
                <div>
                  <ImagePlus size={28} />
                  <span>No poster selected</span>
                </div>
              )}
            </div>

            <label className="production-button production-button-secondary edit-poster-change-button">

              <ImagePlus size={16} />

              {posterPreview
                ? "Change Poster"
                : "Add Poster"}

              <input
                type="file"
                accept="image/*"
                hidden
                disabled={submitting}
                onChange={handlePosterChange}
              />

            </label>

            <span className="production-form-hint">
              Select an image to replace the current poster.
              Maximum size: 5 MB.
            </span>

          </div>

          {/* PRODUCTION NAME */}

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
              maxLength={150}
              required
              disabled={submitting}
              placeholder="Enter production name"
            />

          </div>

          {/* PRODUCTION CODE */}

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
            />

            <span className="production-form-hint">
              Production codes must be unique within your organization.
            </span>

          </div>

          {/* DATES */}

          <div className="production-form-row">

            <div className="production-form-group">

              <label htmlFor="edit-production-start">
                Start Date
              </label>

              <input
                id="edit-production-start"
                type="date"
                name="start_date"
                value={formData.start_date}
                onChange={handleChange}
                disabled={submitting}
              />

            </div>

            <div className="production-form-group">

              <label htmlFor="edit-production-end">
                Expected End Date
              </label>

              <input
                id="edit-production-end"
                type="date"
                name="end_date"
                value={formData.end_date}
                min={formData.start_date || undefined}
                onChange={handleChange}
                disabled={submitting}
              />

            </div>

          </div>

          {/* DIRECTOR AND PRODUCER */}

          <div className="production-form-row">

            <div className="production-form-group">

              <label htmlFor="edit-production-director">
                Director
              </label>

              <input
                id="edit-production-director"
                type="text"
                name="director_name"
                value={formData.director_name}
                onChange={handleChange}
                disabled={submitting}
                placeholder="Director name"
              />

            </div>

            <div className="production-form-group">

              <label htmlFor="edit-production-producer">
                Producer
              </label>

              <input
                id="edit-production-producer"
                type="text"
                name="producer_name"
                value={formData.producer_name}
                onChange={handleChange}
                disabled={submitting}
                placeholder="Producer name"
              />

            </div>

          </div>

          {/* TOTAL BUDGET */}

          <div className="production-form-group">

            <label htmlFor="edit-production-budget">
              Total Production Budget (₹)
            </label>

            <input
              id="edit-production-budget"
              type="number"
              name="total_budget"
              value={formData.total_budget}
              onChange={handleChange}
              min="0"
              step="0.01"
              disabled={submitting}
              placeholder="Enter total production budget"
            />

          </div>

          {/* DESCRIPTION */}

          <div className="production-form-group">

            <label htmlFor="edit-production-description">
              Description
            </label>

            <textarea
              id="edit-production-description"
              name="description"
              value={formData.description}
              onChange={handleDescriptionChange}
              rows={4}
              maxLength={1000}
              disabled={submitting}
              placeholder="Write a short production description..."
            />

            <span className="production-form-hint">
              {countWords(formData.description)} / 100 words
            </span>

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
              disabled={submitting}
            >
              {submitting
                ? "Saving..."
                : "Save Changes"}
            </button>

          </div>

        </form>

      </div>
    </div>
  );
}