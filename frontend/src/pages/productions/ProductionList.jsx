import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { FolderOpen, AlertCircle } from "lucide-react";

import { useAuth } from "../../context/AuthContext";

import {
  getProductions,
  createProduction,
} from "../../services/productionService";

import ProductionHeader from "../../components/productions/List/ProductionHeader";
import ProductionStats from "../../components/productions/List/ProductionStats";
import ProductionFilters from "../../components/productions/List/ProductionFilters";
import ProductionGrid from "../../components/productions/List/ProductionGrid";
import CreateProductionModal from "../../components/productions/CreateProductionModal";

import "../../components/productions/List/ProductionList.css";

function getErrorMessage(error) {
  const data = error?.response?.data;

  if (!data) {
    return error?.message || "Something went wrong. Please try again.";
  }

  if (typeof data.detail === "string") {
    return data.detail;
  }

  if (typeof data.message === "string") {
    return data.message;
  }

  if (typeof data === "string") {
    return data;
  }

  const firstField = Object.keys(data)[0];

  if (firstField) {
    const value = data[firstField];

    if (Array.isArray(value)) {
      return value[0];
    }

    if (typeof value === "string") {
      return value;
    }
  }

  return "Unable to complete the request. Please try again.";
}

export default function ProductionList() {
  const navigate = useNavigate();
  const { organization } = useAuth();

  const userRole = organization?.role;
  const isOwner = userRole === "OWNER";

  const [productions, setProductions] = useState([]);

  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const [error, setError] = useState("");
  const [modalError, setModalError] = useState("");

  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);

  const [searchQuery, setSearchQuery] = useState("");
  const [selectedStatus, setSelectedStatus] = useState("ALL");

  const fetchProductions = useCallback(async (showRefresh = false) => {
    try {
      if (showRefresh) {
        setRefreshing(true);
      } else {
        setLoading(true);
      }

      setError("");

      const response = await getProductions();

      const data = response?.data ?? response;

      const productionList = Array.isArray(data)
        ? data
        : Array.isArray(data?.results)
          ? data.results
          : null;

      if (!productionList) {
        throw new Error("Unexpected production data received from server.");
      }

      setProductions(productionList);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    fetchProductions();
  }, [fetchProductions]);

  const stats = useMemo(() => {
    return {
      total: productions.length,
      active: productions.filter(
        (item) => item.status === "ACTIVE"
      ).length,
      planned: productions.filter(
        (item) => item.status === "PLANNED"
      ).length,
      completed: productions.filter(
        (item) => item.status === "COMPLETED"
      ).length,
    };
  }, [productions]);

  const filteredProductions = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();

    return productions.filter((production) => {
      const matchesSearch =
        !query ||
        (production.name || "").toLowerCase().includes(query) ||
        (production.code || "").toLowerCase().includes(query);

      const matchesStatus =
        selectedStatus === "ALL" ||
        production.status === selectedStatus;

      return matchesSearch && matchesStatus;
    });
  }, [productions, searchQuery, selectedStatus]);

  async function handleCreateProduction(formData) {
    try {
      setSubmitting(true);
      setModalError("");

      await createProduction(formData);

      setIsCreateModalOpen(false);

      await fetchProductions(true);

      return true;
    } catch (err) {
      setModalError(getErrorMessage(err));
      return false;
    } finally {
      setSubmitting(false);
    }
  }

  function handleViewDetails(id) {
    navigate(`/productions/${id}`);
  }

  function handleOpenCreateModal() {
    setModalError("");
    setIsCreateModalOpen(true);
  }

  function handleCloseCreateModal() {
    if (!submitting) {
      setIsCreateModalOpen(false);
      setModalError("");
    }
  }

  return (
    <div className="production-page">
      <ProductionHeader
        isOwner={isOwner}
        onCreate={handleOpenCreateModal}
        onRefresh={() => fetchProductions(true)}
        refreshing={refreshing}
      />

      <ProductionStats stats={stats} />

      <ProductionFilters
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        selectedStatus={selectedStatus}
        onStatusChange={setSelectedStatus}
        totalCount={productions.length}
        filteredCount={filteredProductions.length}
      />

      {error && (
        <div className="production-error-message">
          <AlertCircle
            size={17}
            style={{
              display: "inline",
              verticalAlign: "middle",
              marginRight: "7px",
            }}
          />
          {error}
        </div>
      )}

      {loading ? (
        <div className="production-grid">
          <div className="production-skeleton" />
          <div className="production-skeleton" />
          <div className="production-skeleton" />
        </div>
      ) : error ? (
        <div className="production-message">
          <div className="production-message-icon">
            <AlertCircle size={23} />
          </div>

          <h3>Unable to load productions</h3>

          <p>Please check your connection and try again.</p>

          <button
            type="button"
            className="production-button production-button-primary"
            style={{ marginTop: "18px" }}
            onClick={() => fetchProductions()}
          >
            Try Again
          </button>
        </div>
      ) : productions.length === 0 ? (
        <div className="production-message">
          <div className="production-message-icon">
            <FolderOpen size={23} />
          </div>

          <h3>No productions yet</h3>

          <p>
            {isOwner
              ? "Create your first production to get started."
              : "Your organization has not created any productions yet."}
          </p>

          {isOwner && (
            <button
              type="button"
              className="production-button production-button-primary"
              style={{ marginTop: "18px" }}
              onClick={handleOpenCreateModal}
            >
              Create Production
            </button>
          )}
        </div>
      ) : filteredProductions.length === 0 ? (
        <div className="production-message">
          <div className="production-message-icon">
            <FolderOpen size={23} />
          </div>

          <h3>No matching productions</h3>

          <p>Try changing your search or status filter.</p>

          <button
            type="button"
            className="production-button production-button-secondary"
            style={{ marginTop: "18px" }}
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
        />
      )}

      <CreateProductionModal
        isOpen={isCreateModalOpen}
        onClose={handleCloseCreateModal}
        onSubmit={handleCreateProduction}
        submitting={submitting}
        error={modalError}
      />
    </div>
  );
}