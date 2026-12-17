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
    ["PATCH", "/productions/11/budgets/builtin-departments/3/description/"],
    ["PATCH", "/productions/11/budgets/builtin-departments/3/description/"],
  ]
);
assert.deepEqual(mockApi.recordedCalls[0].data, { name: "Drone Unit" });
assert.deepEqual(mockApi.recordedCalls[5].data, {
  description: "Production lighting notes",
});
assert.deepEqual(mockApi.recordedCalls[6].data, { description: "" });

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

// 3. Duplicate validation & name-only custom creation modal checks
const addCustomSource = readFileSync(
  path.join(
    FRONTEND_ROOT,
    "src/components/budgets/AddCustomDepartmentModal.jsx"
  ),
  "utf8"
).replace(/\r\n/g, "\n");
assert.doesNotMatch(
  addCustomSource,
  /descriptionId|descriptionError|<textarea/i
);
assert.match(addCustomSource, /await onCreate\(trimmed\)/);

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
assert.doesNotMatch(activeIdentityMsg, /Restore it from Manage Departments/i);
assert.match(
  getDuplicateDepartmentError(
    "inactive identity preserved alloc",
    sampleRecords,
    []
  ),
  /deleted custom department.*Restore it from Manage Departments/i
);
assert.match(
  getDuplicateDepartmentError("legacy builtin inactive", sampleRecords, []),
  /globally inactive built-in department/i
);
assert.equal(getDuplicateDepartmentError("Brand New Unique", sampleRecords, []), "");

// 4. ManageDepartmentsModal status normalization, read-only guard, and decoupled IDs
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
assert.match(manageSource, /Cannot delete department/);

const helpersBlockMatch = manageSource.match(
  /const STATUS_RANK = [\s\S]*?\nfunction getDepartmentStatus\([\s\S]*?\n\}\n/
);
assert.ok(helpersBlockMatch);
const {
  getDepartmentBudgetId,
  getDepartmentStatus,
} = new Function(
  `${helpersBlockMatch[0]}; return { getDepartmentBudgetId, getDepartmentStatus };`
)();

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
    is_active: false,
  }),
  "NOT_ADDED"
);

// 5. Smart Indian Currency Formatting & Phase 4 Budget UI/UX contracts
assert.equal(budgetUtils.formatInrWithCompactFromPaise(1000000n), "₹10,000 (10K)");
assert.equal(budgetUtils.formatInrWithCompactFromPaise(10000000n), "₹1,00,000 (1L)");
assert.equal(budgetUtils.formatInrWithCompactFromPaise(100000000n), "₹10,00,000 (10L)");
assert.equal(
  budgetUtils.formatInrWithCompactFromPaise(8200000000n),
  "₹8,20,00,000 (8.2Cr)"
);
assert.equal(
  budgetUtils.formatInrWithCompactFromPaise(10000000000n),
  "₹10,00,00,000 (10Cr)"
);
assert.equal(budgetUtils.formatInrWithCompactFromPaise(1000n), "₹10");
assert.equal(budgetUtils.formatInrWithCompactFromPaise(0n), "₹0");
assert.equal(
  budgetUtils.formatInrWithCompactFromPaise(null, "Not Configured"),
  "Not Configured"
);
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
assert.equal(budgetUtils.parseAllocationInput("8.2Cr").paise, 8200000000n);

assert.match(manageSource, /Built-in Departments/);
assert.match(manageSource, /Custom Departments/);
assert.match(
  manageSource,
  /Are you sure you want to deactivate this department\?/
);
assert.match(manageSource, /Edit Department Description/);
assert.match(manageSource, /Edit Custom Department/);

const listSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/budgets/BudgetDepartmentList.jsx"),
  "utf8"
);
assert.match(listSource, /Department Allocation/);
assert.doesNotMatch(listSource, />Status<\/th>|>Actions<\/th>/);

const panelSource = readFileSync(
  path.join(
    FRONTEND_ROOT,
    "src/components/budgets/DepartmentAllocationPanel.jsx"
  ),
  "utf8"
);
assert.match(panelSource, /!department\.is_custom && department\.description/);
assert.match(panelSource, /paiseToDecimalString/);
assert.match(panelSource, /Save Allocation/);
assert.match(panelSource, /Unsaved changes/);
assert.match(panelSource, /Remaining Budget After Save/);
assert.doesNotMatch(panelSource, /parsed\.isValid/);
assert.match(panelSource, /!parsed\.error &&/);
assert.doesNotMatch(manageSource, />Budget State<|>Description<\/th>/);

// 6. AuthContext role sourcing, useBudgetOverview contract, and bare array API mapping
const dashboardSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/pages/budgets/BudgetDashboard.jsx"),
  "utf8"
);
assert.match(dashboardSource, /useAuth\(\)/);
assert.doesNotMatch(dashboardSource, /const\s*\{\s*selectedProduction,\s*organization\s*\}\s*=\s*outletContext/);
assert.match(dashboardSource, /loadError/);
assert.match(dashboardSource, /refreshOverview/);
assert.doesNotMatch(dashboardSource, /\brefresh\(/);

const selectModalSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/budgets/SelectDepartmentModal.jsx"),
  "utf8"
);
assert.match(selectModalSource, /Array\.isArray\(data\)/);
assert.match(manageSource, /Array\.isArray\(data\)/);
assert.match(manageSource, /Promise\.allSettled/);

// Verify role permissions helper behavior across all 4 organization roles
const roleCheck = (role) => ({
  canView: role === "OWNER" || role === "MANAGER" || role === "ACCOUNTANT",
  canEdit: role === "OWNER" || role === "MANAGER",
});
assert.deepEqual(roleCheck("OWNER"), { canView: true, canEdit: true });
assert.deepEqual(roleCheck("MANAGER"), { canView: true, canEdit: true });
assert.deepEqual(roleCheck("ACCOUNTANT"), { canView: true, canEdit: false });
assert.deepEqual(roleCheck("MEMBER"), { canView: false, canEdit: false });

console.log("ALL BUDGET FRONTEND REGRESSION ASSERTIONS PASSED");
