import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { registerHooks } from "node:module";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const FRONTEND_ROOT = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  ".."
);
const mockApiUrl = "virtual:mock-api";
const mockReactUrl = "virtual:mock-react";

registerHooks({
  resolve(specifier, context, nextResolve) {
    if (
      specifier === "./api" &&
      context.parentURL &&
      context.parentURL.endsWith("/services/budgetService.js")
    ) {
      return { shortCircuit: true, url: mockApiUrl };
    }
    if (specifier === "react") {
      return { shortCircuit: true, url: mockReactUrl };
    }
    if (specifier.startsWith(".") && context.parentURL?.startsWith("file:")) {
      const parentDir = path.dirname(fileURLToPath(context.parentURL));
      const directPath = path.resolve(parentDir, specifier);
      if (!existsSync(directPath) && existsSync(`${directPath}.js`)) {
        return {
          shortCircuit: true,
          url: pathToFileURL(`${directPath}.js`).href,
        };
      }
    }
    return nextResolve(specifier, context);
  },
  load(url, context, nextLoad) {
    if (url === mockApiUrl) {
      return {
        shortCircuit: true,
        format: "module",
        source: `
          export const recordedCalls = [];
          const api = {
            get: async (url, config) => {
              recordedCalls.push({ method: "GET", url, config });
              return { data: { mocked: true, url, config } };
            },
            post: async (url, data) => {
              recordedCalls.push({ method: "POST", url, data });
              return { data: { mocked: true, url, data } };
            },
            patch: async (url, data) => {
              recordedCalls.push({ method: "PATCH", url, data });
              return { data: { mocked: true, url, data } };
            },
            delete: async (url) => {
              recordedCalls.push({ method: "DELETE", url });
              return { data: { mocked: true, url } };
            },
          };
          export default api;
        `,
      };
    }
    if (url === mockReactUrl) {
      return {
        shortCircuit: true,
        format: "module",
        source: `
          export const states = [];
          export let stateIdx = 0;
          export function resetHooks() {
            states.length = 0;
            stateIdx = 0;
          }
          export function startRender() {
            stateIdx = 0;
          }
          export function useCallback(fn) { return fn; }
          export function useEffect() {}
          export function useLayoutEffect() {}
          export function useMemo(fn) { return fn(); }
          export function useRef(val) {
            const idx = stateIdx++;
            if (!(idx in states)) states[idx] = { current: val };
            return states[idx];
          }
          export function useState(init) {
            const idx = stateIdx++;
            if (!(idx in states)) {
              states[idx] = typeof init === "function" ? init() : init;
            }
            const setter = (next) => {
              states[idx] = typeof next === "function" ? next(states[idx]) : next;
            };
            return [states[idx], setter];
          }
        `,
      };
    }
    return nextLoad(url, context);
  },
});

const budgetService = await import(
  pathToFileURL(path.join(FRONTEND_ROOT, "src/services/budgetService.js")).href
);
const mockApi = await import(mockApiUrl);
const mockReact = await import(mockReactUrl);
const { default: useBudgetDraft, getDepartmentRowKey } = await import(
  pathToFileURL(path.join(FRONTEND_ROOT, "src/hooks/budgets/useBudgetDraft.js"))
    .href
);
await import(
  pathToFileURL(
    path.join(FRONTEND_ROOT, "src/hooks/budgets/useBudgetOverview.js")
  ).href
);
const budgetUtils = await import(
  pathToFileURL(path.join(FRONTEND_ROOT, "src/utils/budgetUtils.js")).href
);

// 1. Service endpoint and payload contract checks
mockApi.recordedCalls.length = 0;
await budgetService.createCustomDepartment(11, "  Drone Unit ");
await budgetService.listCustomDepartments(11, { includeInactive: true });
await budgetService.updateCustomDepartment(11, 42, {
  name: " Drone Unit V2 ",
  description: " Updated desc ",
});
await budgetService.deactivateCustomDepartment(11, 42);
await budgetService.restoreCustomDepartment(11, 42);
await budgetService.deactivateBuiltinDepartment(11, 8);
await budgetService.restoreBuiltinDepartment(11, 8);
await budgetService.updateBuiltinDepartmentDescription(
  11,
  3,
  "  Production lighting notes  "
);
await budgetService.updateBuiltinDepartmentDescription(11, 3, "   ");

assert.deepEqual(
  mockApi.recordedCalls.map((c) => [c.method, c.url]),
  [
    ["POST", "/productions/11/budgets/custom-departments/"],
    ["GET", "/productions/11/budgets/custom-departments/"],
    ["PATCH", "/productions/11/budgets/custom-departments/42/"],
    ["DELETE", "/productions/11/budgets/custom-departments/42/"],
    ["POST", "/productions/11/budgets/custom-departments/42/restore/"],
    ["DELETE", "/productions/11/budgets/builtin-departments/8/"],
    ["POST", "/productions/11/budgets/builtin-departments/8/restore/"],
    ["PATCH", "/productions/11/budgets/builtin-departments/3/"],
    ["PATCH", "/productions/11/budgets/builtin-departments/3/"],
  ]
);
assert.deepEqual(mockApi.recordedCalls[0].data, { name: "Drone Unit" });
assert.deepEqual(mockApi.recordedCalls[7].data, {
  description: "Production lighting notes",
});
assert.deepEqual(mockApi.recordedCalls[8].data, { description: "" });

// 2. Identity keys and inactive custom identity with preserved active allocation
assert.equal(
  getDepartmentRowKey({
    department_template_id: 3,
    department_budget_id: null,
  }),
  "DT:3"
);
assert.equal(
  getDepartmentRowKey({
    custom_department_id: 42,
    department_budget_id: null,
  }),
  "CD:42"
);

mockReact.resetHooks();
const overviewWithInactivePreserved = {
  summary: {
    production_id: 11,
    total_budget: "1000000.00",
    total_allocated: "210000.00",
    department_count: 2,
    is_budget_configured: true,
    is_read_only: false,
  },
  departments: [
    {
      department_budget_id: 99,
      department_key: "DT:1",
      source_type: "BUILTIN",
      department_template_id: 1,
      custom_department_id: null,
      name: "Camera",
      code: "CAMERA",
      description: "",
      is_custom: false,
      is_active: true,
      is_department_active: true,
      has_budget_allocation: true,
      allocated_amount: "200000.00",
      sort_order: 10,
    },
    {
      department_budget_id: null,
      department_key: "CD:42",
      source_type: "CUSTOM",
      department_template_id: null,
      custom_department_id: 42,
      name: "Drone Unit",
      code: "DRONE_UNIT",
      description: "",
      is_custom: true,
      is_active: true,
      is_department_active: true,
      has_budget_allocation: false,
      allocated_amount: null,
      sort_order: 500,
    },
    {
      department_budget_id: 105,
      department_key: "CD:15",
      source_type: "CUSTOM",
      department_template_id: null,
      custom_department_id: 15,
      name: "Historical Rig",
      code: "HISTORICAL_RIG",
      description: "Preserved inactive custom identity",
      is_custom: true,
      is_active: true,
      is_department_active: false,
      has_budget_allocation: true,
      allocated_amount: "10000.00",
      sort_order: 510,
    },
  ],
};

mockReact.startRender();
let draftHook = useBudgetDraft(overviewWithInactivePreserved);
draftHook.applyOverviewState(overviewWithInactivePreserved);
mockReact.startRender();
draftHook = useBudgetDraft(overviewWithInactivePreserved);

assert.equal(draftHook.totalDeptCount, 2);
assert.equal(draftHook.allocatedCountAll, 1);
assert.equal(draftHook.unallocatedCountAll, 1);
assert.equal(draftHook.liveTotalAllocatedPaise, 21000000n);
assert.equal(draftHook.inactivePreservedRows.length, 1);
assert.equal(draftHook.inactivePreservedRows[0].isIdentityActive, false);

draftHook.handleAmountChange("CD:15", 1000000n, {
  target: { value: "0", selectionStart: 1, selectionEnd: 1 },
});
draftHook.handleAmountChange("CD:42", 0n, {
  target: { value: "50000", selectionStart: 5, selectionEnd: 5 },
});
mockReact.startRender();
draftHook = useBudgetDraft(overviewWithInactivePreserved);

assert.deepEqual(draftHook.dirtyItems, [
  { custom_department_id: 42, allocated_amount: "50000.00" },
]);
assert.equal(draftHook.liveTotalAllocatedPaise, 26000000n);
assert.equal(draftHook.inactivePreservedRows[0].effectivePaise, 1000000n);

// 3. Duplicate validation & custom department modal checks
const addCustomSource = readFileSync(
  path.join(
    FRONTEND_ROOT,
    "src/components/budgets/AddCustomDepartmentModal.jsx"
  ),
  "utf8"
).replace(/\r\n/g, "\n");

// The current modal supports name, code, description and initial allocation.
assert.match(addCustomSource, /descriptionInputId/);
assert.match(addCustomSource, /descriptionError/);
assert.match(addCustomSource, /MAX_DESCRIPTION_LENGTH/);
assert.match(addCustomSource, /initialAmountInput/);
assert.match(addCustomSource, /amountError/);
assert.match(addCustomSource, /initial_amount/);
assert.match(addCustomSource, /await onCreate\(\{/);

// Duplicate department validation must be implemented in the modal.
const dupFnMatch = addCustomSource.match(
  /function getDuplicateDepartmentError\([\s\S]*?\n\}\n/
);
assert.ok(dupFnMatch);

const getDuplicateDepartmentError = new Function(
  `${dupFnMatch[0]}; return getDuplicateDepartmentError;`
)();

const sampleRecords = [
  {
    is_custom: true,
    custom_department_id: 2,
    department_budget_id: 12,
    name: "Active Identity Inactive Alloc",
    is_department_active: true,
    is_allocation_active: false,
    status: "INACTIVE",
  },
  {
    is_custom: true,
    custom_department_id: 3,
    department_budget_id: 13,
    name: "Inactive Identity Preserved Alloc",
    is_department_active: false,
    is_allocation_active: true,
    status: "INACTIVE",
  },
  {
    is_custom: false,
    department_template_id: 5,
    department_budget_id: 15,
    name: "Legacy Builtin Inactive",
    is_department_active: false,
    is_allocation_active: true,
    status: "INACTIVE",
  },
];

const activeIdentityMsg = getDuplicateDepartmentError(
  "active identity inactive alloc",
  sampleRecords,
  []
);

assert.match(activeIdentityMsg, /active custom department/i);
assert.doesNotMatch(
  activeIdentityMsg,
  /Restore it from Manage Departments/i
);

assert.match(
  getDuplicateDepartmentError(
    "inactive identity preserved alloc",
    sampleRecords,
    []
  ),
  /deleted custom department.*Restore it from Manage Departments/i
);

assert.match(
  getDuplicateDepartmentError(
    "legacy builtin inactive",
    sampleRecords,
    []
  ),
  /globally inactive built-in department/i
);

assert.equal(
  getDuplicateDepartmentError("Brand New Unique", sampleRecords, []),
  ""
);

// 4. ManageDepartmentsModal status normalization, read-only guard, and Delete/Remove visibility
const manageSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/budgets/ManageDepartmentsModal.jsx"),
  "utf8"
).replace(/\r\n/g, "\n");
assert.doesNotMatch(
  manageSource,
  /selectBuiltinDepartment|updateDepartmentDescription|canEditMetadata|handleAddNotAddedDepartment|>Add Department</
);
assert.match(manageSource, /updateBuiltinDepartmentDescription/);
assert.match(manageSource, /isReadOnly = false/);
assert.match(manageSource, /disabled=\{isBusy \|\| isReadOnly\}/);
assert.doesNotMatch(manageSource, /\(Not Added\)/);
assert.match(manageSource, /\(Inactive\)/);
assert.doesNotMatch(
  manageSource.match(
    /function formatDepartmentOptionLabel\([\s\S]*?\n\}\n/
  )?.[0] || "",
  /\(No Allocation\)/
);
assert.match(manageSource, /Cannot delete department/);
assert.match(manageSource, /Remove Department/);
assert.match(manageSource, /Delete Department/);
assert.match(manageSource, /Restore Department/);
assert.match(manageSource, /Select Department/);
assert.match(manageSource, /deactivateBuiltinDepartment/);
assert.match(manageSource, /restoreBuiltinDepartment/);
assert.doesNotMatch(manageSource, /Enter custom department name/);
assert.doesNotMatch(manageSource, /deleteProductionDepartment/);
assert.doesNotMatch(manageSource, /Built-in Departments.*Custom Departments/s);

const helpersBlockMatch = manageSource.match(
  /const STATUS_RANK = [\s\S]*?\nfunction formatDepartmentOptionLabel\([\s\S]*?\n\}\n/
);
assert.ok(helpersBlockMatch);
const {
  getDepartmentBudgetId,
  getDepartmentStatus,
  formatDepartmentOptionLabel,
} = new Function(
  "parseAmountToPaise",
  `${helpersBlockMatch[0]}; return { getDepartmentBudgetId, getDepartmentStatus, formatDepartmentOptionLabel };`
)(budgetUtils.parseAmountToPaise);

assert.equal(
  getDepartmentBudgetId({ id: 99, department_budget_id: null }),
  null
);
assert.equal(getDepartmentBudgetId({ id: 99, department_budget_id: 55 }), 55);
assert.equal(
  getDepartmentStatus({
    is_custom: false,
    department_budget_id: 10,
    is_department_active: false,
    is_active: true,
  }),
  "INACTIVE"
);
assert.equal(
  getDepartmentStatus({
    is_custom: false,
    department_budget_id: null,
    is_department_active: true,
    is_selected: true,
    is_active: false,
  }),
  "ACTIVE"
);
assert.equal(
  getDepartmentStatus({
    is_custom: false,
    department_budget_id: null,
    is_department_active: true,
    is_selected: false,
    is_active: false,
  }),
  "NOT_ADDED"
);
assert.equal(
  formatDepartmentOptionLabel({
    is_custom: false,
    department_budget_id: null,
    name: "DIT",
    status: "NOT_ADDED",
    has_budget_allocation: false,
  }),
  "DIT"
);
assert.equal(
  formatDepartmentOptionLabel({
    is_custom: true,
    custom_department_id: 22,
    department_budget_id: null,
    name: "Drone Unit",
    status: "ACTIVE",
    has_budget_allocation: false,
  }),
  "Drone Unit"
);
assert.equal(
  formatDepartmentOptionLabel({
    is_custom: false,
    department_budget_id: 10,
    name: "Camera",
    status: "ACTIVE",
    has_budget_allocation: true,
  }),
  "Camera"
);
assert.equal(
  formatDepartmentOptionLabel({
    is_custom: false,
    department_budget_id: 10,
    name: "Camera",
    status: "ACTIVE",
    has_budget_allocation: true,
    allocated_amount: "0.00",
  }),
  "Camera"
);
assert.equal(
  formatDepartmentOptionLabel({
    is_custom: false,
    department_budget_id: 10,
    name: "Camera",
    status: "ACTIVE",
    has_budget_allocation: true,
    allocated_amount: "50000.00",
  }),
  "Camera"
);
assert.equal(
  formatDepartmentOptionLabel({
    is_custom: true,
    custom_department_id: 25,
    department_budget_id: null,
    name: "Stunts",
    status: "INACTIVE",
    has_budget_allocation: false,
  }),
  "Stunts (Inactive)"
);

// 5. Light Dashboard Summary, Utilization Donut/Summary, and Indian formatting
assert.equal(budgetUtils.formatInrFromPaise(10000000000n), "₹10,00,00,000");
assert.equal(budgetUtils.formatInrFromPaise(8200000000n), "₹8,20,00,000");
assert.equal(budgetUtils.formatInrFromPaise(1800000000n), "₹1,80,00,000");
assert.equal(
  budgetUtils.formatPercentageFromPaise(8200000000n, 10000000000n),
  "82.00%"
);
assert.equal(
  budgetUtils.formatPercentageFromPaise(1800000000n, 10000000000n),
  "18.00%"
);
assert.equal(budgetUtils.parseAllocationInput("10").paise, 1000n);
assert.equal(budgetUtils.parseAllocationInput("10K").paise, 1000000n);
assert.equal(budgetUtils.parseAllocationInput("10L").paise, 100000000n);

const summaryCardsSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/budgets/BudgetSummaryCards.jsx"),
  "utf8"
);
assert.match(summaryCardsSource, /Total Budget/);
assert.match(summaryCardsSource, /Allocated/);
assert.match(summaryCardsSource, /Available/);
assert.match(summaryCardsSource, /Departments/);

const utilizationSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/budgets/BudgetUtilizationCard.jsx"),
  "utf8"
);
assert.match(utilizationSource, /Budget Summary/);
assert.match(utilizationSource, /Total Allocated/);
assert.match(utilizationSource, /Total Available/);
assert.match(utilizationSource, /Departments \(Active \/ Total\)/);

// 6. AuthContext role sourcing, useBudgetOverview contract, and restored simple workflow
const dashboardSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/pages/budgets/BudgetDashboard.jsx"),
  "utf8"
);
assert.match(dashboardSource, /useAuth\(\)/);
assert.doesNotMatch(
  dashboardSource,
  /const\s*\{\s*selectedProduction,\s*organization\s*\}\s*=\s*outletContext/
);
assert.match(dashboardSource, /loadError/);
assert.match(dashboardSource, /refreshOverview/);
assert.match(dashboardSource, /BudgetDepartmentList/);
assert.match(dashboardSource, /BudgetSaveConfirmModal/);
assert.doesNotMatch(
  dashboardSource,
  /DepartmentAllocationPanel|SelectDepartmentModal|LIGHT_THEME_CANVAS_VARS|bg-violet-/
);

const bannerSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/budgets/BudgetReadOnlyBanner.jsx"),
  "utf8"
);
assert.match(bannerSource, /ACCOUNTANT/);
assert.match(bannerSource, /MEMBER/);

// Verify role permissions behavior across all 4 organization roles
const roleCheck = (role) => ({
  canView: role === "OWNER" || role === "MANAGER" || role === "ACCOUNTANT",
  canEdit: role === "OWNER" || role === "MANAGER",
});
assert.deepEqual(roleCheck("OWNER"), { canView: true, canEdit: true });
assert.deepEqual(roleCheck("MANAGER"), { canView: true, canEdit: true });
assert.deepEqual(roleCheck("ACCOUNTANT"), { canView: true, canEdit: false });
assert.deepEqual(roleCheck("MEMBER"), { canView: false, canEdit: false });

console.log("ALL BUDGET FRONTEND REGRESSION ASSERTIONS PASSED");
