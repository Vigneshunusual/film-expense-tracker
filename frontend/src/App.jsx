import { Route, Routes } from "react-router-dom";

// Public pages
import Register from "./pages/Register";
import Login from "./pages/Login";
import AcceptInvitation from "./pages/AcceptInvitation";

// Route protection
import ProtectedRoute from "./components/ProtectedRoute";

// Layout
import DashboardLayout from "./layouts/DashboardLayout";

// Dashboard
import Dashboard from "./pages/Dashboard";

// Production pages
import ProductionList from "./pages/productions/ProductionList";
import ProductionDetails from "./pages/productions/ProductionDetails";

// Budget pages
import BudgetDashboard from "./pages/budgets/BudgetDashboard";

// Schedule pages
import ScheduleDashboard from "./pages/schedules/ScheduleDashboard";
import ScheduleDetails from "./pages/schedules/ScheduleDetails";
import ShootingDayOverview from "./pages/schedules/ShootingDayOverview";
import DepartmentEstimateEditor from "./pages/schedules/DepartmentEstimateEditor";

function App() {
  return (
    <Routes>
      {/* Public Routes */}
      <Route path="/register" element={<Register />} />
      <Route path="/login" element={<Login />} />
      <Route
        path="/invitations/:token"
        element={<AcceptInvitation />}
      />

      {/* Protected Routes */}
      <Route element={<ProtectedRoute />}>
        {/* Shared Dashboard Layout */}
        <Route element={<DashboardLayout />}>
          <Route path="/dashboard" element={<Dashboard />} />

          {/* Production Management */}
          <Route
            path="/productions"
            element={<ProductionList />}
          />
          <Route
            path="/productions/:id"
            element={<ProductionDetails />}
          />

          {/* Budget Management */}
          <Route
            path="/budgets"
            element={<BudgetDashboard />}
          />

          {/* Schedule Management — Screens 1–4 */}
          <Route
            path="/schedule"
            element={<ScheduleDashboard />}
          />
          <Route
            path="/schedule/:scheduleId"
            element={<ScheduleDetails />}
          />
          <Route
            path="/schedule/:scheduleId/days/:dayId"
            element={<ShootingDayOverview />}
          />
          <Route
            path="/schedule/:scheduleId/days/:dayId/estimate"
            element={<DepartmentEstimateEditor />}
          />
        </Route>
      </Route>
    </Routes>
  );
}

export default App;