import {
  ArrowLeft,
  Edit,
  Play,
  CheckCircle2,
  Archive,
  RotateCcw,
  RefreshCw,
} from "lucide-react";

import ProductionStatusBadge from "./ProductionStatusBadge";

export default function ProductionDetailsHeader({
  production,
  canEdit,
  isOwner,
  isProcessing,
  onBack,
  onEdit,
  onActivate,
  onComplete,
  onArchive,
  onRestore,
}) {
  return (
    <section className="production-detail-header">

      {/* BACK NAVIGATION */}

      <button
        type="button"
        className="production-back-button"
        onClick={onBack}
      >
        <ArrowLeft size={17} />
        Back to Productions
      </button>

      {/* TITLE AND ACTIONS */}

      <div className="production-detail-heading">

        {/* LEFT: PRODUCTION NAME AND CODE */}

        <div className="production-detail-title-area">

          <div className="production-detail-title-row">

            <h1>{production.name}</h1>

            <ProductionStatusBadge
              status={production.status}
            />

          </div>

          <p>
            Production Code:
            <strong>{production.code}</strong>
          </p>

        </div>

        {/* RIGHT: ALL ACTION BUTTONS */}

        <div className="production-detail-actions">

          {/* EDIT */}

          {canEdit && production.status !== "ARCHIVED" && (
            <button
              type="button"
              className="production-detail-button secondary"
              onClick={onEdit}
              disabled={isProcessing}
            >
              <Edit size={16} />
              Edit Production
            </button>
          )}

          {/* ACTIVATE */}

          {isOwner && production.status === "PLANNED" && (
            <button
              type="button"
              className="production-detail-button success"
              onClick={onActivate}
              disabled={isProcessing}
            >
              {isProcessing ? (
                <RefreshCw
                  size={16}
                  className="production-spin"
                />
              ) : (
                <Play size={16} />
              )}

              Activate
            </button>
          )}

          {/* COMPLETE */}

          {isOwner && production.status === "ACTIVE" && (
            <button
              type="button"
              className="production-detail-button primary"
              onClick={onComplete}
              disabled={isProcessing}
            >
              {isProcessing ? (
                <RefreshCw
                  size={16}
                  className="production-spin"
                />
              ) : (
                <CheckCircle2 size={16} />
              )}

              Complete Production
            </button>
          )}

          {/* ARCHIVE */}

          {isOwner && production.status !== "ARCHIVED" && (
            <button
              type="button"
              className="production-detail-button warning"
              onClick={onArchive}
              disabled={isProcessing}
            >
              <Archive size={16} />
              Archive
            </button>
          )}

          {/* RESTORE */}

          {isOwner && production.status === "ARCHIVED" && (
            <button
              type="button"
              className="production-detail-button success"
              onClick={onRestore}
              disabled={isProcessing}
            >
              {isProcessing ? (
                <RefreshCw
                  size={16}
                  className="production-spin"
                />
              ) : (
                <RotateCcw size={16} />
              )}

              Restore Production
            </button>
          )}

        </div>

      </div>

    </section>
  );
}