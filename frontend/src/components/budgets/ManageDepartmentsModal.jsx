import {
  useCallback,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
} from "react";
import {
  AlertCircle,
  CheckCircle2,
  Loader2,
  RotateCcw,
  Trash2,
  X,
} from "lucide-react";

import ConfirmDialog from "../productions/shared/ConfirmDialog";
import {
  deleteProductionDepartment,
  listProductionDepartments,
  restoreProductionDepartment,
  updateDepartmentDescription,
} from "../../services/budgetService";
import {
  formatInrFromPaise,
  parseAmountToPaise,
} from "../../utils/budgetUtils";
import {
  extractApiErrorMessage,
  extractApiFieldErrors,
} from "../../utils/productionUtils";

const MAX_DESCRIPTION_LENGTH = 1000;
const SAVE_AUTO_CLOSE_MS = 2000;
const ACTION_SUCCESS_DISMISS_MS = 3000;

function sortDepartmentRecords(items) {
  return [...items].sort((a, b) => {
    if (a.is_active !== b.is_active) {
      return a.is_active ? -1 : 1;
    }
    if ((a.sort_order ?? 0) !== (b.sort_order ?? 0)) {
      return (a.sort_order ?? 0) - (b.sort_order ?? 0);
    }
    return (a.name || "").localeCompare(b.name || "");
  });
}

function ManageDepartmentsDialog({
  productionId,
  productionName = "",
  onClose,
  onDepartmentMutated,
  onNotify,
}) {
  const titleId = useId();
  const selectId = useId();
  const descriptionId = useId();

  const [departments, setDepartments] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [description, setDescription] = useState("");
  const [isLoadingList, setIsLoadingList] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [reloadNonce, setReloadNonce] = useState(0);

  const [activeAction, setActiveAction] = useState("");
  const [actionError, setActionError] = useState("");
  const [actionSuccess, setActionSuccess] = useState("");
  const [isConfirmDeleteOpen, setIsConfirmDeleteOpen] = useState(false);
  const [isDeleteBlockedOpen, setIsDeleteBlockedOpen] = useState(false);
  const [deleteBlockedMessage, setDeleteBlockedMessage] = useState("");

  const closeTimerRef = useRef(null);
  const successTimerRef = useRef(null);

  const isBusy = Boolean(activeAction);

  const clearTimers = useCallback(() => {
    if (closeTimerRef.current !== null) {
      clearTimeout(closeTimerRef.current);
      closeTimerRef.current = null;
    }
    if (successTimerRef.current !== null) {
      clearTimeout(successTimerRef.current);
      successTimerRef.current = null;
    }
  }, []);

  useEffect(() => {
    return () => {
      clearTimers();
    };
  }, [clearTimers]);

  useEffect(() => {
    const controller = new AbortController();

    listProductionDepartments(productionId, { signal: controller.signal })
      .then((data) => {
        if (controller.signal.aborted) {
          return;
        }
        const sorted = sortDepartmentRecords(Array.isArray(data) ? data : []);
        setDepartments(sorted);
        setLoadError("");
        setIsLoadingList(false);
        setSelectedId(null);
        setDescription("");
      })
      .catch((err) => {
        if (err?.name === "CanceledError" || err?.code === "ERR_CANCELED") {
          return;
        }
        setLoadError(
          extractApiErrorMessage(err, "Unable to load production departments.")
        );
        setIsLoadingList(false);
      });

    return () => {
      controller.abort();
    };
  }, [productionId, reloadNonce]);

  useEffect(() => {
    function handleKeyDown(event) {
      if (
        event.key === "Escape" &&
        !isBusy &&
        !isConfirmDeleteOpen &&
        !isDeleteBlockedOpen
      ) {
        onClose();
      }
    }

    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [isBusy, isConfirmDeleteOpen, isDeleteBlockedOpen, onClose]);

  const selectedDept = useMemo(
    () => departments.find((item) => item.id === selectedId) || null,
    [departments, selectedId]
  );

  const savedPaise = useMemo(() => {
    if (!selectedDept) {
      return null;
    }
    return parseAmountToPaise(selectedDept.allocated_amount);
  }, [selectedDept]);

  const trimmedDescription = description.trim();
  const originalDescription = (selectedDept?.description || "").trim();
  const isDescriptionDirty = Boolean(
    selectedDept && trimmedDescription !== originalDescription
  );

  const replaceDepartmentInList = useCallback((updatedRecord) => {
    setDepartments((prev) =>
      sortDepartmentRecords(
        prev.map((item) =>
          item.id === updatedRecord.id ? updatedRecord : item
        )
      )
    );
  }, []);

  const handleSelectDepartment = (event) => {
    clearTimers();
    const rawValue = event.target.value;
    if (!rawValue) {
      setSelectedId(null);
      setDescription("");
      setActionError("");
      setActionSuccess("");
      setIsConfirmDeleteOpen(false);
      setIsDeleteBlockedOpen(false);
      setDeleteBlockedMessage("");
      return;
    }

    const nextId = Number(rawValue);
    const nextDept = departments.find((item) => item.id === nextId) || null;
    setSelectedId(nextId);
    setDescription(nextDept?.description || "");
    setActionError("");
    setActionSuccess("");
    setIsConfirmDeleteOpen(false);
    setIsDeleteBlockedOpen(false);
    setDeleteBlockedMessage("");
  };

  const handleRetryLoad = () => {
    clearTimers();
    setIsLoadingList(true);
    setLoadError("");
    setReloadNonce((prev) => prev + 1);
  };

  const handleSaveDescription = async (event) => {
    event.preventDefault();
    if (!selectedDept || isBusy) {
      return;
    }

    if (trimmedDescription.length > MAX_DESCRIPTION_LENGTH) {
      setActionError(
        `Department description cannot exceed ${MAX_DESCRIPTION_LENGTH} characters.`
      );
      return;
    }

    clearTimers();

    try {
      setActiveAction("save");
      setActionError("");
      setActionSuccess("");

      const updated = await updateDepartmentDescription(
        productionId,
        selectedDept.id,
        trimmedDescription
      );
      replaceDepartmentInList(updated);
      setDescription(updated.description || "");
      setActionSuccess(`Saved description for "${updated.name}".`);
      onDepartmentMutated?.({
        action: "save",
        department: updated,
      });
      onNotify?.({
        type: "success",
        title: "Description updated",
        message: `Updated description for ${updated.name}.`,
      });

      closeTimerRef.current = setTimeout(() => {
        closeTimerRef.current = null;
        onClose();
      }, SAVE_AUTO_CLOSE_MS);
    } catch (err) {
      const fieldErrors = extractApiFieldErrors(err);
      setActionError(
        fieldErrors.description ||
          extractApiErrorMessage(err, "Unable to update department description.")
      );
    } finally {
      setActiveAction("");
    }
  };

  const handleRequestDelete = () => {
    if (!selectedDept || !selectedDept.is_active || isBusy) {
      return;
    }

    clearTimers();
    setActionError("");
    setActionSuccess("");

    if (savedPaise === null) {
      setDeleteBlockedMessage(
        "Unable to verify the saved allocation. Please reload the department and try again."
      );
      setIsDeleteBlockedOpen(true);
      return;
    }

    if (savedPaise !== 0n) {
      setDeleteBlockedMessage(
        `Cannot delete "${selectedDept.name}" yet. Its saved allocation is ${formatInrFromPaise(
          savedPaise
        )}. Please first set the allocation to ₹0 and save the budget changes before deleting this department.`
      );
      setIsDeleteBlockedOpen(true);
      return;
    }

    setIsConfirmDeleteOpen(true);
  };

  const handleConfirmDelete = async () => {
    if (!selectedDept || isBusy) {
      return;
    }

    clearTimers();

    try {
      setActiveAction("delete");
      setActionError("");
      setActionSuccess("");

      const deactivated = await deleteProductionDepartment(
        productionId,
        selectedDept.id
      );
      setIsConfirmDeleteOpen(false);
      replaceDepartmentInList(deactivated);
      setActionSuccess(
        `"${deactivated.name}" removed from this production. You can restore it anytime below.`
      );
      onDepartmentMutated?.({
        action: "delete",
        department: deactivated,
      });
      onNotify?.({
        type: "info",
        title: "Department deleted",
        message: `${deactivated.name} removed from this production.`,
      });

      successTimerRef.current = setTimeout(() => {
        successTimerRef.current = null;
        setActionSuccess("");
      }, ACTION_SUCCESS_DISMISS_MS);
    } catch (err) {
      setIsConfirmDeleteOpen(false);
      const fieldErrors = extractApiFieldErrors(err);
      setActionError(
        fieldErrors.allocated_amount ||
          extractApiErrorMessage(err, "Unable to delete department.")
      );
    } finally {
      setActiveAction("");
    }
  };

  const handleRestore = async () => {
    if (!selectedDept || selectedDept.is_active || isBusy) {
      return;
    }

    clearTimers();

    try {
      setActiveAction("restore");
      setActionError("");
      setActionSuccess("");

      const restored = await restoreProductionDepartment(
        productionId,
        selectedDept.id
      );
      replaceDepartmentInList(restored);
      setActionSuccess(`"${restored.name}" restored to this production.`);
      onDepartmentMutated?.({
        action: "restore",
        department: restored,
      });
      onNotify?.({
        type: "success",
        title: "Department restored",
        message: `${restored.name} is active again in this production.`,
      });

      successTimerRef.current = setTimeout(() => {
        successTimerRef.current = null;
        setActionSuccess("");
      }, ACTION_SUCCESS_DISMISS_MS);
    } catch (err) {
      const fieldErrors = extractApiFieldErrors(err);
      setActionError(
        fieldErrors.allocated_amount ||
          fieldErrors.name ||
          extractApiErrorMessage(err, "Unable to restore department.")
      );
    } finally {
      setActiveAction("");
    }
  };

  return (
    <>
      <div
        className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-[2px]"
        onMouseDown={(event) => {
          if (event.target === event.currentTarget && !isBusy) {
            onClose();
          }
        }}
      >
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby={titleId}
          className="max-h-[90dvh] w-full max-w-lg overflow-y-auto rounded-2xl border border-border bg-card p-5 text-card-foreground shadow-xl sm:p-6"
        >
          {/* Header */}
          <div className="flex items-start justify-between gap-4 border-b border-border pb-4">
            <div>
              <h2
                id={titleId}
                className="text-base font-semibold tracking-tight text-foreground"
              >
                Manage Departments
              </h2>
              <p className="mt-1 text-xs text-muted-foreground">
                {productionName
                  ? `Manage departments belonging to ${productionName}.`
                  : "Manage departments belonging to this production."}
              </p>
            </div>

            <button
              type="button"
              aria-label="Close modal"
              disabled={isBusy}
              onClick={onClose}
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-accent hover:text-foreground disabled:opacity-50"
            >
              <X size={18} />
            </button>
          </div>

          {/* Body */}
          {isLoadingList ? (
            <div className="flex items-center justify-center gap-2 py-10 text-sm text-muted-foreground">
              <Loader2 size={16} className="animate-spin" />
              <span>Loading production departments...</span>
            </div>
          ) : loadError ? (
            <div className="mt-4 rounded-xl border border-destructive/30 bg-destructive/10 p-4">
              <div className="flex items-start gap-2.5 text-destructive">
                <AlertCircle size={16} className="mt-0.5 shrink-0" />
                <div className="min-w-0 flex-1">
                  <p className="text-xs font-medium">{loadError}</p>
                  <button
                    type="button"
                    onClick={handleRetryLoad}
                    className="mt-2.5 inline-flex h-8 items-center rounded-lg border border-border bg-background px-3 text-xs font-medium text-foreground hover:bg-accent"
                  >
                    Try Again
                  </button>
                </div>
              </div>
            </div>
          ) : departments.length === 0 ? (
            <div className="py-8 text-center">
              <p className="text-sm font-medium text-foreground">
                No departments added to this production yet.
              </p>
              <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">
                Allocate an amount to any built-in department or create a Custom
                Department first to manage it here.
              </p>
              <div className="mt-5 flex justify-end">
                <button
                  type="button"
                  onClick={onClose}
                  className="inline-flex h-9 items-center justify-center rounded-xl border border-border bg-background px-4 text-sm font-medium hover:bg-accent"
                >
                  Close
                </button>
              </div>
            </div>
          ) : (
            <form onSubmit={handleSaveDescription} className="mt-4 space-y-4">
              {/* Select Department */}
              <div>
                <label
                  htmlFor={selectId}
                  className="block text-sm font-medium text-foreground"
                >
                  Select Department
                </label>
                <select
                  id={selectId}
                  value={selectedId ?? ""}
                  disabled={isBusy}
                  onChange={handleSelectDepartment}
                  className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none transition-colors focus:border-ring focus:ring-2 focus:ring-ring/20 disabled:opacity-60"
                >
                  <option value="">Select a department</option>
                  {departments.map((dept) => (
                    <option key={dept.id} value={dept.id}>
                      {dept.is_active ? dept.name : `${dept.name} (Inactive)`}
                    </option>
                  ))}
                </select>
              </div>

              {/* Department Description (shown once a department is selected) */}
              {selectedDept && (
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <label
                      htmlFor={descriptionId}
                      className="block text-sm font-medium text-foreground"
                    >
                      Department Description
                    </label>
                    <span className="text-[11px] tabular-nums text-muted-foreground">
                      {trimmedDescription.length}/{MAX_DESCRIPTION_LENGTH}
                    </span>
                  </div>

                  <textarea
                    id={descriptionId}
                    rows={3}
                    maxLength={MAX_DESCRIPTION_LENGTH}
                    disabled={isBusy}
                    placeholder="Enter or update department description..."
                    value={description}
                    onChange={(event) => {
                      setDescription(event.target.value);
                      if (actionError) {
                        setActionError("");
                      }
                      if (actionSuccess) {
                        setActionSuccess("");
                      }
                    }}
                    className="mt-1.5 w-full resize-none rounded-xl border border-input bg-background px-3 py-2.5 text-sm text-foreground outline-none transition-colors focus:border-ring focus:ring-2 focus:ring-ring/20 disabled:opacity-60"
                  />
                </div>
              )}

              {actionError && (
                <div
                  role="alert"
                  className="flex items-start gap-2 rounded-xl border border-destructive/30 bg-destructive/10 px-3.5 py-2.5 text-xs font-medium text-destructive"
                >
                  <AlertCircle size={15} className="mt-0.5 shrink-0" />
                  <span>{actionError}</span>
                </div>
              )}

              {actionSuccess && (
                <div className="flex items-start gap-2 rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-3.5 py-2.5 text-xs font-medium text-emerald-700 dark:text-emerald-300">
                  <CheckCircle2 size={15} className="mt-0.5 shrink-0" />
                  <span>{actionSuccess}</span>
                </div>
              )}

              {/* Footer: Status Action Left (when selected) + Cancel & Save Changes Right */}
              <div className="flex flex-col-reverse gap-3 border-t border-border pt-4 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  {selectedDept &&
                    (selectedDept.is_active ? (
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={handleRequestDelete}
                        className="inline-flex h-9 w-full items-center justify-center gap-1.5 rounded-xl border border-destructive/30 bg-background px-3.5 text-xs font-medium text-destructive transition-colors hover:bg-destructive/10 disabled:opacity-50 sm:w-auto"
                      >
                        {activeAction === "delete" ? (
                          <Loader2 size={14} className="animate-spin" />
                        ) : (
                          <Trash2 size={14} />
                        )}
                        Delete Department
                      </button>
                    ) : (
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={handleRestore}
                        className="inline-flex h-9 w-full items-center justify-center gap-1.5 rounded-xl border border-blue-500/30 bg-blue-500/10 px-3.5 text-xs font-medium text-blue-700 transition-colors hover:bg-blue-500/15 disabled:opacity-50 dark:text-blue-300 sm:w-auto"
                      >
                        {activeAction === "restore" ? (
                          <Loader2 size={14} className="animate-spin" />
                        ) : (
                          <RotateCcw size={14} />
                        )}
                        Restore Department
                      </button>
                    ))}
                </div>

                <div className="flex items-center justify-end gap-2">
                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={onClose}
                    className="inline-flex h-9 items-center justify-center rounded-xl border border-border bg-background px-4 text-xs font-medium text-foreground transition-colors hover:bg-accent disabled:opacity-50"
                  >
                    Cancel
                  </button>

                  <button
                    type="submit"
                    disabled={isBusy || !selectedDept || !isDescriptionDirty}
                    className="inline-flex h-9 items-center justify-center gap-1.5 rounded-xl bg-emerald-600 px-4 text-xs font-semibold text-white transition-colors hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {activeAction === "save" && (
                      <Loader2 size={14} className="animate-spin" />
                    )}
                    {activeAction === "save" ? "Saving..." : "Save Changes"}
                  </button>
                </div>
              </div>
            </form>
          )}
        </div>
      </div>

      <ConfirmDialog
        isOpen={isDeleteBlockedOpen}
        title="Cannot delete this department"
        description={deleteBlockedMessage}
        confirmLabel="Understood"
        cancelLabel="Close"
        variant="warning"
        onConfirm={() => {
          setIsDeleteBlockedOpen(false);
          setDeleteBlockedMessage("");
        }}
        onCancel={() => {
          setIsDeleteBlockedOpen(false);
          setDeleteBlockedMessage("");
        }}
      />

      <ConfirmDialog
        isOpen={isConfirmDeleteOpen}
        title={`Delete "${selectedDept?.name || "department"}"?`}
        description={`This will remove "${selectedDept?.name || "this department"}" from ${
          productionName || "this production"
        } while keeping its history and global template intact. You can restore it later from Manage Departments.`}
        confirmLabel={
          activeAction === "delete" ? "Deleting..." : "Delete Department"
        }
        cancelLabel="Cancel"
        variant="danger"
        isProcessing={activeAction === "delete"}
        onConfirm={handleConfirmDelete}
        onCancel={() => {
          if (!isBusy) {
            setIsConfirmDeleteOpen(false);
          }
        }}
      />
    </>
  );
}

export default function ManageDepartmentsModal({ isOpen, ...props }) {
  if (!isOpen) {
    return null;
  }

  return <ManageDepartmentsDialog {...props} />;
}