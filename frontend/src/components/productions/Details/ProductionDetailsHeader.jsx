
import {
  Archive,
  ArrowLeft,
  CheckCircle2,
  Edit,
  Play,
  RefreshCw,
  RotateCcw,
} from "lucide-react";

import ProductionStatusBadge from "./ProductionStatusBadge";

export default function ProductionDetailsHeader({
  production,
  canEdit,
  isOwner,
  isProcessing,

  // Identifies which lifecycle action is currently being processed.
  // Defaults to null to remain compatible with existing parent components.
  processingAction = null,

  onBack,
  onEdit,
  onActivate,
  onComplete,
  onArchive,
  onRestore,
}) {
  // Show the spinner only for the action currently being processed.
  // When processingAction is null, retain the previous isProcessing behavior
  // for Activate, Complete, and Restore.
  const isActivating =
    isProcessing && (!processingAction || processingAction === "activate");

  const isCompleting =
    isProcessing && (!processingAction || processingAction === "complete");

  const isArchiving =
    isProcessing && processingAction === "archive";

  const isRestoring =
    isProcessing && (!processingAction || processingAction === "restore");

  return (
    // Semantic header identifies this section as the production page header.
    <header className="production-details-header">
      <button
        type="button"
        className="production-back-button"
        onClick={onBack}
      >
        {/* Decorative icon is hidden from screen readers. */}
        <ArrowLeft size={16} aria-hidden="true" />
        <span>Back to Productions</span>
      </button>

      <div className="production-detail-toolbar">
        <div className="production-detail-title-area">
          <div className="production-detail-title-row">
            <h1>{production.name}</h1>

            {/* Desktop production status badge. */}
            <div className="production-status-desktop">
              <ProductionStatusBadge status={production.status} />
            </div>
          </div>

          <p>
            Production Code:
            <strong>{production.code}</strong>
          </p>
        </div>

        <div className="production-detail-actions">
          {/* Managers and owners who can edit can use this button.
              Archived productions cannot be edited here. */}
          {canEdit && production.status !== "ARCHIVED" && (
            <button
              type="button"
              className="production-detail-button secondary"
              onClick={onEdit}
              disabled={isProcessing}
            >
              <Edit size={15} aria-hidden="true" />
              <span>Edit Production</span>
            </button>
          )}

          {/* Only the owner can activate a planned production. */}
          {isOwner && production.status === "PLANNED" && (
            <button
              type="button"
              className="production-detail-button success"
              onClick={onActivate}
              disabled={isProcessing}
              aria-busy={isActivating}
            >
              {isActivating ? (
                <RefreshCw
                  size={15}
                  className="production-spin"
                  aria-hidden="true"
                />
              ) : (
                <Play size={15} aria-hidden="true" />
              )}
              <span>
                {isActivating ? "Activating..." : "Activate Production"}
              </span>
            </button>
          )}

          {/* Only the owner can complete an active production. */}
          {isOwner && production.status === "ACTIVE" && (
            <button
              type="button"
              className="production-detail-button primary"
              onClick={onComplete}
              disabled={isProcessing}
              aria-busy={isCompleting}
            >
              {isCompleting ? (
                <RefreshCw
                  size={15}
                  className="production-spin"
                  aria-hidden="true"
                />
              ) : (
                <CheckCircle2 size={15} aria-hidden="true" />
              )}
              <span>
                {isCompleting ? "Completing..." : "Complete Production"}
              </span>
            </button>
          )}

          {/* Only the owner can archive a non-archived production. */}
          {isOwner && production.status !== "ARCHIVED" && (
            <button
              type="button"
              className="production-detail-button warning"
              onClick={onArchive}
              disabled={isProcessing}
              aria-busy={isArchiving}
            >
              {isArchiving ? (
                <RefreshCw
                  size={15}
                  className="production-spin"
                  aria-hidden="true"
                />
              ) : (
                <Archive size={15} aria-hidden="true" />
              )}
              <span>{isArchiving ? "Archiving..." : "Archive"}</span>
            </button>
          )}

          {/* Only the owner can restore an archived production. */}
          {isOwner && production.status === "ARCHIVED" && (
            <button
              type="button"
              className="production-detail-button success"
              onClick={onRestore}
              disabled={isProcessing}
              aria-busy={isRestoring}
            >
              {isRestoring ? (
                <RefreshCw
                  size={15}
                  className="production-spin"
                  aria-hidden="true"
                />
              ) : (
                <RotateCcw size={15} aria-hidden="true" />
              )}
              <span>
                {isRestoring ? "Restoring..." : "Restore Production"}
              </span>
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
