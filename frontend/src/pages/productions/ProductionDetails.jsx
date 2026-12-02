import { useCallback, useEffect, useState } from "react";
import { useNavigate, useOutletContext, useParams } from "react-router-dom";
import { AlertCircle, ArrowLeft, CheckCircle2, X } from "lucide-react";

import { useAuth } from "../../context/AuthContext";
import {
  activateProduction,
  archiveProduction,
  completeProduction,
  getProduction,
  restoreProduction,
  updateProduction,
} from "../../services/productionService";
import {
  extractApiErrorMessage,
  extractApiFieldErrors,
} from "../../utils/productionUtils";

import ProductionDetailsHeader from "../../components/productions/Details/ProductionDetailsHeader";
import ProductionOverview from "../../components/productions/Details/ProductionOverview";
import EditProductionModal from "../../components/productions/EditProductionModal";
import ConfirmDialog from "../../components/productions/shared/ConfirmDialog";

import "../../components/productions/Details/ProductionDetails.css";

const LIFECYCLE_DIALOG_CONFIG = {
  activate: {
    title: "Activate production?",
    getDescription: (name) =>
      `Activate "${name}"? Its status will move from Planned to Active.`,
    confirmLabel: "Activate Production",
    variant: "success",
  },
  complete: {
    title: "Complete production?",
    getDescription: (name) =>
      `Mark "${name}" as Completed? This indicates production work has finished.`,
    confirmLabel: "Complete Production",
    variant: "default",
  },
  archive: {
    title: "Archive production?",
    getDescription: (name) =>
      `Archive "${name}"? Archived productions become read-only until restored.`,
    confirmLabel: "Archive Production",
    variant: "warning",
  },
  restore: {
    title: "Restore production?",
    getDescription: (name) =>
      `Restore "${name}"? It will return to Planned status so you can edit or activate it again.`,
    confirmLabel: "Restore Production",
    variant: "success",
  },
};

export default function ProductionDetails() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { organization } = useAuth();
  const outletContext = useOutletContext() || {};
  const refreshSidebarProductions = outletContext.refreshProductions;

  const userRole = organization?.role;
  const canEdit = userRole === "OWNER" || userRole === "MANAGER";
  const isOwner = userRole === "OWNER";

  const [production, setProduction] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [successMessage, setSuccessMessage] = useState("");

  const [isEditModalOpen, setIsEditModalOpen] = useState(false);
  const [isUpdating, setIsUpdating] = useState(false);
  const [updateError, setUpdateError] = useState("");
  const [updateFieldErrors, setUpdateFieldErrors] = useState({});

  const [confirmAction, setConfirmAction] = useState(null);
  const [processingAction, setProcessingAction] = useState(null);

  useEffect(() => {
    let isActive = true;

    async function loadProduction() {
      try {
        const data = await getProduction(id);

        if (!isActive) {
          return;
        }

        setProduction(data);
        setError("");
      } catch (err) {
        if (!isActive) {
          return;
        }

        setError(
          extractApiErrorMessage(err, "Unable to load production details.")
        );
      } finally {
        if (isActive) {
          setLoading(false);
        }
      }
    }

    loadProduction();

    return () => {
      isActive = false;
    };
  }, [id]);

  // Auto-hide success message after 10 seconds.
  useEffect(() => {
    if (!successMessage) {
      return undefined;
    }

    const timer = window.setTimeout(() => {
      setSuccessMessage("");
    }, 10000);

    return () => window.clearTimeout(timer);
  }, [successMessage]);

  const fetchProduction = useCallback(
    async ({ showLoader = true } = {}) => {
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
          extractApiErrorMessage(err, "Unable to load production details.")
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

  const syncAfterChange = useCallback(async () => {
    await fetchProduction({ showLoader: false });

    if (typeof refreshSidebarProductions === "function") {
      await refreshSidebarProductions();
    }
  }, [fetchProduction, refreshSidebarProductions]);

  async function handleUpdateProduction(formData) {
    try {
      setIsUpdating(true);
      setUpdateError("");
      setUpdateFieldErrors({});
      setSuccessMessage("");

      // Pass FormData directly so edits and poster uploads/removals reach Django intact.
      await updateProduction(id, formData);
      await syncAfterChange();

      setIsEditModalOpen(false);
      setSuccessMessage("Production details updated successfully.");
    } catch (err) {
      setUpdateFieldErrors(extractApiFieldErrors(err));
      setUpdateError(
        extractApiErrorMessage(
          err,
          "Unable to update production. Please try again."
        )
      );
    } finally {
      setIsUpdating(false);
    }
  }

  async function handleConfirmLifecycleAction() {
    if (!confirmAction) {
      return;
    }

    const action = confirmAction;

    try {
      setProcessingAction(action);
      setError("");
      setSuccessMessage("");

      if (action === "activate") {
        await activateProduction(id);
        await syncAfterChange();
        setConfirmAction(null);
        setSuccessMessage("Production activated successfully.");
      } else if (action === "complete") {
        await completeProduction(id);
        await syncAfterChange();
        setConfirmAction(null);
        setSuccessMessage("Production completed successfully.");
      } else if (action === "archive") {
        await archiveProduction(id);

        if (typeof refreshSidebarProductions === "function") {
          await refreshSidebarProductions();
        }

        setConfirmAction(null);
        navigate("/productions", {
          state: {
            message: "Production archived successfully.",
          },
        });
      } else if (action === "restore") {
        await restoreProduction(id);
        await syncAfterChange();
        setConfirmAction(null);
        setSuccessMessage(
          "Production restored successfully. Its status is now Planned."
        );
      }
    } catch (err) {
      const actionLabels = {
        activate: "Unable to activate production.",
        complete: "Unable to complete production.",
        archive: "Unable to archive production.",
        restore: "Unable to restore production.",
      };

      setConfirmAction(null);
      setError(
        extractApiErrorMessage(
          err,
          actionLabels[action] || "Unable to complete action."
        )
      );
    } finally {
      setProcessingAction(null);
    }
  }

  const isSwitchingProduction = Boolean(
    production && String(production.id) !== String(id)
  );

  if (loading || isSwitchingProduction) {
    return (
      <div className="production-details-page" aria-busy="true">
        <div className="production-details-shell">
          <div className="production-details-skeleton-box h-5 w-36" />
          <div className="mt-4 flex flex-wrap items-center justify-between gap-4 border-b border-border pb-5">
            <div className="space-y-2">
              <div className="production-details-skeleton-box h-8 w-52" />
              <div className="production-details-skeleton-box h-4 w-36" />
            </div>
            <div className="flex gap-2">
              <div className="production-details-skeleton-box h-9 w-32" />
              <div className="production-details-skeleton-box h-9 w-36" />
            </div>
          </div>

          <div className="mt-6 grid grid-cols-1 gap-7 md:grid-cols-[240px_1fr]">
            <div className="production-details-skeleton-box h-[340px] w-[240px]" />
            <div className="space-y-4">
              <div className="production-details-skeleton-box h-12 w-full" />
              <div className="grid grid-cols-2 gap-4">
                <div className="production-details-skeleton-box h-16 w-full" />
                <div className="production-details-skeleton-box h-16 w-full" />
                <div className="production-details-skeleton-box h-16 w-full" />
                <div className="production-details-skeleton-box h-16 w-full" />
              </div>
              <div className="production-details-skeleton-box h-24 w-full" />
            </div>
          </div>
        </div>
      </div>
    );
  }

  if (error && !production) {
    return (
      <div className="production-details-page">
        <button
          type="button"
          className="production-back-button"
          onClick={() => navigate("/productions")}
        >
          <ArrowLeft size={16} aria-hidden="true" />
          <span>Back to Productions</span>
        </button>

        <div className="production-details-error-card">
          <h2>Unable to load production</h2>
          <p>{error}</p>

          <button
            type="button"
            className="production-button production-button-primary production-details-retry"
            onClick={() => fetchProduction({ showLoader: true })}
          >
            Try Again
          </button>
        </div>
      </div>
    );
  }

  if (!production) {
    return null;
  }

  const dialogConfig = confirmAction
    ? LIFECYCLE_DIALOG_CONFIG[confirmAction]
    : null;

  return (
    <div className="production-details-page">
      <main className="production-details-shell">
        <ProductionDetailsHeader
          production={production}
          canEdit={canEdit}
          isOwner={isOwner}
          isProcessing={Boolean(processingAction)}
          processingAction={processingAction}
          onBack={() => navigate("/productions")}
          onEdit={() => {
            setUpdateError("");
            setUpdateFieldErrors({});
            setIsEditModalOpen(true);
          }}
          onActivate={() => setConfirmAction("activate")}
          onComplete={() => setConfirmAction("complete")}
          onArchive={() => setConfirmAction("archive")}
          onRestore={() => setConfirmAction("restore")}
        />

        {successMessage && (
          <div role="status" className="production-detail-success">
            <CheckCircle2 size={18} aria-hidden="true" />
            <span className="flex-1">{successMessage}</span>
            <button
              type="button"
              onClick={() => setSuccessMessage("")}
              aria-label="Dismiss success message"
              className="rounded p-1 opacity-75 transition-opacity hover:opacity-100"
            >
              <X size={15} />
            </button>
          </div>
        )}

        {error && (
          <div role="alert" className="production-detail-error">
            <AlertCircle size={18} aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        <ProductionOverview production={production} />
      </main>

      <EditProductionModal
        isOpen={isEditModalOpen}
        onClose={() => {
          if (!isUpdating) {
            setIsEditModalOpen(false);
            setUpdateError("");
            setUpdateFieldErrors({});
          }
        }}
        onSubmit={handleUpdateProduction}
        production={production}
        submitting={isUpdating}
        error={updateError}
        fieldErrors={updateFieldErrors}
      />

      <ConfirmDialog
        isOpen={Boolean(dialogConfig)}
        title={dialogConfig?.title || ""}
        description={
          dialogConfig
            ? dialogConfig.getDescription(production.name)
            : ""
        }
        confirmLabel={dialogConfig?.confirmLabel || "Confirm"}
        variant={dialogConfig?.variant || "default"}
        isProcessing={Boolean(processingAction)}
        onConfirm={handleConfirmLifecycleAction}
        onCancel={() => {
          if (!processingAction) {
            setConfirmAction(null);
          }
        }}
      />
    </div>
  );
}