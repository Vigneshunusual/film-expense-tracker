import { useCallback, useEffect, useState } from "react";

import {
  useNavigate,
  useParams,
  useOutletContext,
} from "react-router-dom";

import {
  RefreshCw,
  CheckCircle2,
  Clapperboard,
} from "lucide-react";

import { useAuth } from "../../context/AuthContext";

import {
  getProduction,
  updateProduction,
  activateProduction,
  completeProduction,
  archiveProduction,
  restoreProduction,
} from "../../services/productionService";

import ProductionDetailsHeader from "../../components/productions/Details/ProductionDetailsHeader";

import ProductionOverview from "../../components/productions/Details/ProductionOverview";

import EditProductionModal from "../../components/productions/EditProductionModal";

import "../../components/productions/Details/ProductionDetails.css";

function getErrorMessage(error, fallback) {
  const data = error?.response?.data;

  if (typeof data?.detail === "string") {
    return data.detail;
  }

  if (typeof data?.message === "string") {
    return data.message;
  }

  if (data && typeof data === "object") {
    const firstError = Object.values(data).flat()[0];

    if (typeof firstError === "string") {
      return firstError;
    }
  }

  return fallback;
}

export default function ProductionDetails() {
  const { id } = useParams();

  const navigate = useNavigate();

  const { organization } = useAuth();

  const outletContext = useOutletContext() || {};

  const refreshProductions = outletContext.refreshProductions;

  const userRole = organization?.role;

  const canEdit =
    userRole === "OWNER" ||
    userRole === "MANAGER";

  const isOwner = userRole === "OWNER";

  const [production, setProduction] = useState(null);

  const [loading, setLoading] = useState(true);

  const [error, setError] = useState("");

  const [successMessage, setSuccessMessage] = useState("");

  const [isEditModalOpen, setIsEditModalOpen] = useState(false);

  const [isUpdating, setIsUpdating] = useState(false);

  const [updateError, setUpdateError] = useState("");

  const [isProcessing, setIsProcessing] = useState(false);

  // =========================================
  // FETCH PRODUCTION
  // =========================================

  const fetchProduction = useCallback(
    async (showLoader = true) => {
      try {
        if (showLoader) {
          setLoading(true);
        }

        setError("");

        const data = await getProduction(id);

        setProduction(data);

        return data;
      } catch (err) {
        setError(
          getErrorMessage(
            err,
            "Unable to load production details."
          )
        );

        return null;
      } finally {
        if (showLoader) {
          setLoading(false);
        }
      }
    },
    [id]
  );

  useEffect(() => {
    fetchProduction();
  }, [fetchProduction]);

  // =========================================
  // SUCCESS MESSAGE - HIDE AFTER 10 SECONDS
  // =========================================

  useEffect(() => {
    if (!successMessage) return;

    const timer = setTimeout(() => {
      setSuccessMessage("");
    }, 10000);

    return () => clearTimeout(timer);
  }, [successMessage]);

  // =========================================
  // REFRESH PRODUCTION DATA
  // =========================================

  const refreshAfterLifecycleAction = async () => {
    await fetchProduction(false);

    if (typeof refreshProductions === "function") {
      await refreshProductions();
    }
  };

  // =========================================
  // UPDATE PRODUCTION
  // =========================================

  const handleUpdateProduction = async (formData) => {
    try {
      setIsUpdating(true);

      setUpdateError("");

      setSuccessMessage("");

      const {
        status,
        ...editableData
      } = formData;

      await updateProduction(id, editableData);

      await refreshAfterLifecycleAction();

      setIsEditModalOpen(false);

      setSuccessMessage(
        "Production details updated successfully."
      );
    } catch (err) {
      setUpdateError(
        getErrorMessage(
          err,
          "Unable to update production. Please try again."
        )
      );
    } finally {
      setIsUpdating(false);
    }
  };

  // =========================================
  // ACTIVATE PRODUCTION
  // =========================================

  const handleActivate = async () => {
    const confirmed = window.confirm(
      `Activate "${production.name}"?`
    );

    if (!confirmed) return;

    try {
      setIsProcessing(true);
      setError("");
      setSuccessMessage("");

      await activateProduction(id);

      await refreshAfterLifecycleAction();

      setSuccessMessage(
        "Production activated successfully."
      );
    } catch (err) {
      setError(
        getErrorMessage(
          err,
          "Unable to activate production."
        )
      );
    } finally {
      setIsProcessing(false);
    }
  };

  // =========================================
  // COMPLETE PRODUCTION
  // =========================================

  const handleComplete = async () => {
    const confirmed = window.confirm(
      `Are you sure you want to complete "${production.name}"?`
    );

    if (!confirmed) return;

    try {
      setIsProcessing(true);
      setError("");
      setSuccessMessage("");

      await completeProduction(id);

      await refreshAfterLifecycleAction();

      setSuccessMessage(
        "Production completed successfully."
      );
    } catch (err) {
      setError(
        getErrorMessage(
          err,
          "Unable to complete production."
        )
      );
    } finally {
      setIsProcessing(false);
    }
  };

  // =========================================
  // ARCHIVE PRODUCTION
  // =========================================

  const handleArchive = async () => {
    const confirmed = window.confirm(
      `Are you sure you want to archive "${production.name}"?`
    );

    if (!confirmed) return;

    try {
      setIsProcessing(true);
      setError("");
      setSuccessMessage("");

      await archiveProduction(id);

      if (typeof refreshProductions === "function") {
        await refreshProductions();
      }

      navigate("/productions", {
        state: {
          message: "Production archived successfully.",
        },
      });
    } catch (err) {
      setError(
        getErrorMessage(
          err,
          "Unable to archive production."
        )
      );
    } finally {
      setIsProcessing(false);
    }
  };

  // =========================================
  // RESTORE PRODUCTION
  // =========================================

  const handleRestore = async () => {
    const confirmed = window.confirm(
      `Restore "${production.name}"? It will return to Planned status.`
    );

    if (!confirmed) return;

    try {
      setIsProcessing(true);
      setError("");
      setSuccessMessage("");

      await restoreProduction(id);

      await refreshAfterLifecycleAction();

      setSuccessMessage(
        "Production restored successfully. Its status is now Planned."
      );
    } catch (err) {
      setError(
        getErrorMessage(
          err,
          "Unable to restore production."
        )
      );
    } finally {
      setIsProcessing(false);
    }
  };

  // =========================================
  // LOADING
  // =========================================

  if (loading) {
    return (
      <div className="production-details-loading">
        <RefreshCw
          size={28}
          className="production-spin"
        />
      </div>
    );
  }

  // =========================================
  // ERROR
  // =========================================

  if (error && !production) {
    return (
      <div className="production-details-page">

        <button
          type="button"
          className="production-back-button"
          onClick={() => navigate("/productions")}
        >
          ← Back to Productions
        </button>

        <div className="production-details-error-card">

          <h2>Unable to load production</h2>

          <p>{error}</p>

          <button
            type="button"
            className="production-button production-button-primary production-details-retry"
            onClick={() => fetchProduction()}
          >
            Try Again
          </button>

        </div>

      </div>
    );
  }

  if (!production) return null;

  // =========================================
  // MAIN PAGE
  // =========================================

  return (
    <div className="production-details-page">

      {/* TOP HEADER */}

      <ProductionDetailsHeader
        production={production}
        canEdit={canEdit}
        isOwner={isOwner}
        isProcessing={isProcessing}
        onBack={() => navigate("/productions")}
        onEdit={() => {
          setUpdateError("");
          setIsEditModalOpen(true);
        }}
        onActivate={handleActivate}
        onComplete={handleComplete}
        onArchive={handleArchive}
        onRestore={handleRestore}
      />

      {/* SUCCESS MESSAGE */}

      {successMessage && (
        <div
          role="status"
          className="production-detail-success"
        >
          <CheckCircle2 size={18} />
          <span>{successMessage}</span>
        </div>
      )}

      {/* ERROR MESSAGE */}

      {error && (
        <div
          role="alert"
          className="production-detail-error"
        >
          {error}
        </div>
      )}

      {/* POSTER + PRODUCTION DETAILS */}

      <ProductionOverview production={production} />

      {/* PRODUCTION WORKSPACE */}

      <section className="production-workspace-card">

        <div className="production-workspace-icon">
          <Clapperboard size={20} />
        </div>

        <div>
          <h2>Production Workspace</h2>

          <p>
            This is the central workspace for this film production.
            Budget management, expense tracking, vendors, payments,
            outstanding amounts and financial reports will be
            developed here in the upcoming modules.
          </p>
        </div>

      </section>

      {/* EDIT PRODUCTION MODAL */}

      <EditProductionModal
        isOpen={isEditModalOpen}
        onClose={() => {
          if (!isUpdating) {
            setIsEditModalOpen(false);
            setUpdateError("");
          }
        }}
        onSubmit={handleUpdateProduction}
        production={production}
        submitting={isUpdating}
        error={updateError}
      />

    </div>
  );
}