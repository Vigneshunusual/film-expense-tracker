
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  useLocation,
  useNavigate,
  useOutletContext,
} from "react-router-dom";
import { AlertCircle, FolderOpen } from "lucide-react";

import { useAuth } from "../../context/AuthContext";

import {
  createProduction,
  getProductions,
} from "../../services/productionService";

import {
  extractApiErrorMessage,
  extractApiFieldErrors,
} from "../../utils/productionUtils";

import ProductionHeader from "../../components/productions/List/ProductionHeader";
import ProductionStats from "../../components/productions/List/ProductionStats";
import ProductionFilters from "../../components/productions/List/ProductionFilters";
import ProductionGrid from "../../components/productions/List/ProductionGrid";
import CreateProductionModal from "../../components/productions/CreateProductionModal";
import ProductionToast from "../../components/productions/shared/ProductionToast";

import "../../components/productions/List/ProductionList.css";

// Extract the production array from either a normal API response
// or a paginated Django REST Framework response.
function extractProductionList(response) {
  const data = response?.data ?? response;

  if (Array.isArray(data)) {
    return data;
  }

  if (Array.isArray(data?.results)) {
    return data.results;
  }

  throw new Error("Unexpected production data received from server.");
}

export default function ProductionList() {
  const navigate = useNavigate();
  const location = useLocation();

  // Get the logged-in user's organization and role.
  const { organization } = useAuth();

  // Read the DashboardLayout context.
  // This allows the sidebar production selector to refresh after creation.
  const outletContext = useOutletContext() || {};
  const refreshSidebarProductions = outletContext.refreshProductions;

  // Only the OWNER can create productions.
  const isOwner = organization?.role === "OWNER";

  // Main production data and loading states.
  const [productions, setProductions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  // General page errors and create-modal errors.
  const [error, setError] = useState("");
  const [modalError, setModalError] = useState("");
  const [modalFieldErrors, setModalFieldErrors] = useState({});

  // Create-production modal visibility.
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);

  // Search and status-filter state.
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedStatus, setSelectedStatus] = useState("ALL");

  // Show a success toast when returning from another page
  // with a message, such as after archiving a production.
  const [toast, setToast] = useState(() => {
    const routeMessage = location.state?.message;

    if (!routeMessage) {
      return null;
    }

    return {
      id: "route-toast",
      type: "success",
      message: routeMessage,
    };
  });

  // Remove the navigation message after reading it.
  // This prevents the same toast from appearing again on refresh.
  useEffect(() => {
    if (location.state?.message) {
      window.history.replaceState({}, "");
    }
  }, [location.state]);

  // Load productions when the page first mounts.
  // The isActive flag prevents state updates if the component
  // unmounts before the API request finishes.
  useEffect(() => {
    let isActive = true;

    async function loadInitialProductions() {
      try {
        const response = await getProductions();
        const productionList = extractProductionList(response);

        if (!isActive) {
          return;
        }

        setProductions(productionList);
        setError("");
      } catch (err) {
        if (!isActive) {
          return;
        }

        setError(
          extractApiErrorMessage(err, "Unable to load productions.")
        );
      } finally {
        if (isActive) {
          setLoading(false);
        }
      }
    }

    loadInitialProductions();

    return () => {
      isActive = false;
    };
  }, []);

  // Reusable function for refreshing the production list.
  // showFullLoader controls whether to show the full-page loading state
  // or only the small refresh-button loading state.
  const fetchProductions = useCallback(async ({ showFullLoader = false } = {}) => {
    try {
      if (showFullLoader) {
        setLoading(true);
      } else {
        setRefreshing(true);
      }

      setError("");

      const response = await getProductions();
      const productionList = extractProductionList(response);

      setProductions(productionList);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Unable to load productions."));
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  // Calculate production summary counts.
  // useMemo avoids recalculating these counts unless productions change.
  const stats = useMemo(() => {
    return {
      total: productions.length,
      active: productions.filter((item) => item.status === "ACTIVE").length,
      planned: productions.filter((item) => item.status === "PLANNED").length,
      completed: productions.filter((item) => item.status === "COMPLETED")
        .length,
    };
  }, [productions]);

  // Apply both search and status filters to the production list.
  const filteredProductions = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();

    return productions.filter((production) => {
      const matchesSearch =
        !query ||
        (production.name || "").toLowerCase().includes(query) ||
        (production.code || "").toLowerCase().includes(query);

      const matchesStatus =
        selectedStatus === "ALL" || production.status === selectedStatus;

      return matchesSearch && matchesStatus;
    });
  }, [productions, searchQuery, selectedStatus]);

  // Create a production and update the page and sidebar afterward.
  async function handleCreateProduction(formData) {
    try {
      setSubmitting(true);
      setModalError("");
      setModalFieldErrors({});

      const created = await createProduction(formData);

      // Close the modal after successful creation.
      setIsCreateModalOpen(false);

      // Refresh the main production list.
      await fetchProductions({ showFullLoader: false });

      // Refresh the production selector in the dashboard sidebar.
      if (typeof refreshSidebarProductions === "function") {
        await refreshSidebarProductions();
      }

      // Show a success notification.
      setToast({
        id: Date.now(),
        type: "success",
        message: `"${created?.name || formData.name}" created in Planned status.`,
      });

      return true;
    } catch (err) {
      // Show backend validation errors under their respective fields.
      setModalFieldErrors(extractApiFieldErrors(err));

      // Also show the general API error message.
      setModalError(
        extractApiErrorMessage(err, "Unable to create production.")
      );

      return false;
    } finally {
      setSubmitting(false);
    }
  }

  // Navigate to the selected production's details page.
  function handleViewDetails(id) {
    navigate(`/productions/${id}`);
  }

  // Open the create modal and clear previous errors.
  function handleOpenCreateModal() {
    setModalError("");
    setModalFieldErrors({});
    setIsCreateModalOpen(true);
  }

  // Close the modal only when a submission is not in progress.
  function handleCloseCreateModal() {
    if (!submitting) {
      setIsCreateModalOpen(false);
      setModalError("");
      setModalFieldErrors({});
    }
  }

  // Dismiss the success or error toast.
  const dismissToast = useCallback(() => {
    setToast(null);
  }, []);

  // When a search is active, poster cards should reveal their details
  // automatically instead of requiring the user to hover.
  const isSearching = Boolean(searchQuery.trim());

  return (
    <div className="production-page">
      {/* Page heading and refresh/create actions. */}
      <ProductionHeader
        isOwner={isOwner}
        onCreate={handleOpenCreateModal}
        onRefresh={() => fetchProductions({ showFullLoader: false })}
        refreshing={refreshing}
      />

      {/* Summary cards also support quick status filtering. */}
      <ProductionStats
        stats={stats}
        selectedStatus={selectedStatus}
        onSelectStatus={setSelectedStatus}
      />

      {/* Search box, status dropdown, and result count. */}
      <ProductionFilters
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        selectedStatus={selectedStatus}
        onStatusChange={setSelectedStatus}
        totalCount={productions.length}
        filteredCount={filteredProductions.length}
      />

      {/* Show a refresh/load error without duplicating the empty-state error. */}
      {error && productions.length > 0 && (
        <div role="alert" className="production-error-message">
          <AlertCircle size={17} aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {/* Loading, error, empty, filtered, and normal production states. */}
      {loading ? (
        <div className="production-grid" aria-busy="true">
          <div className="production-skeleton" />
          <div className="production-skeleton" />
          <div className="production-skeleton" />
          <div className="production-skeleton" />
          <div className="production-skeleton" />
          <div className="production-skeleton" />
        </div>
      ) : error && productions.length === 0 ? (
        <div className="production-message">
          <div className="production-message-icon">
            <AlertCircle size={22} aria-hidden="true" />
          </div>

          <h3>Unable to load productions</h3>
          <p>{error}</p>

          <button
            type="button"
            className="production-button production-button-primary mt-4"
            onClick={() => fetchProductions({ showFullLoader: true })}
          >
            Try Again
          </button>
        </div>
      ) : productions.length === 0 ? (
        <div className="production-message">
          <div className="production-message-icon">
            <FolderOpen size={22} aria-hidden="true" />
          </div>

          <h3>No productions yet</h3>

          <p>
            {isOwner
              ? "Create your first production to start organizing schedules and budgets."
              : "Your organization has not created any productions yet."}
          </p>

          {isOwner && (
            <button
              type="button"
              className="production-button production-button-primary mt-4"
              onClick={handleOpenCreateModal}
            >
              Create Production
            </button>
          )}
        </div>
      ) : filteredProductions.length === 0 ? (
        <div className="production-message">
          <div className="production-message-icon">
            <FolderOpen size={22} aria-hidden="true" />
          </div>

          <h3>No matching productions</h3>
          <p>Try adjusting your search term or status filter.</p>

          <button
            type="button"
            className="production-button production-button-secondary mt-4"
            onClick={() => {
              setSearchQuery("");
              setSelectedStatus("ALL");
            }}
          >
            Clear Filters
          </button>
        </div>
      ) : (
        <ProductionGrid
          productions={filteredProductions}
          onViewDetails={handleViewDetails}
          showOverlayAlways={isSearching}
        />
      )}

      {/* Create modal receives both general and individual field errors. */}
      <CreateProductionModal
        isOpen={isCreateModalOpen}
        onClose={handleCloseCreateModal}
        onSubmit={handleCreateProduction}
        submitting={submitting}
        error={modalError}
        fieldErrors={modalFieldErrors}
      />

      {/* Shared toast component for creation and navigation feedback. */}
      <ProductionToast toast={toast} onDismiss={dismissToast} />
    </div>
  );
}
