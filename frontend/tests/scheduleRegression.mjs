import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import {
  formatScheduleDate,
  formatScheduleDateRange,
  getScheduleStatusMeta,
} from "../src/utils/scheduleUtils.js";

const FRONTEND_ROOT = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  ".."
);

// 1. Date & status utility assertions
assert.equal(formatScheduleDate("2026-12-25"), "25 Dec 2026");
assert.equal(formatScheduleDate(null, "Not set"), "Not set");
assert.equal(formatScheduleDate("", "Not set"), "Not set");
assert.equal(
  formatScheduleDateRange(null, null),
  "Dates not scheduled"
);
assert.equal(getScheduleStatusMeta("PLANNED").label, "Planned");
assert.equal(getScheduleStatusMeta("ACTIVE").label, "Active");

// 2. ScheduleFormModal supports Schedule Start Date in Create & Edit modes
const formModalSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/ScheduleFormModal.jsx"),
  "utf8"
);
assert.match(formModalSource, /Schedule Start Date \(Optional\)/);
assert.match(formModalSource, /id="schedule-start-date-input"/);
assert.match(formModalSource, /type="date"/);
assert.match(formModalSource, /startDate !== initialStartDate/);
assert.match(formModalSource, /start_date:\s*startDate\s*\|\|\s*null/);
assert.match(formModalSource, /Clear Date/);
assert.match(formModalSource, /Boolean\(liveNameError\)/);

// 3. ScheduleDetails header displays Start Date cleanly without redundant "Dates not scheduled"
const detailsSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/pages/schedules/ScheduleDetails.jsx"),
  "utf8"
);
assert.match(detailsSource, /Start Date:/);
assert.match(
  detailsSource,
  /formatScheduleDate\(schedule\.start_date,\s*"Not set"\)/
);
assert.doesNotMatch(detailsSource, /formatScheduleDateRange/);

// 4. ScheduleCard displays optional Start Date and hides "Dates not scheduled" when start_date exists
const cardSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/ScheduleCard.jsx"),
  "utf8"
);
assert.match(cardSource, /schedule\.start_date/);
assert.match(cardSource, /Start Date:\s*\{formatScheduleDate\(schedule\.start_date\)\}/);
assert.match(cardSource, /!schedule\.start_date/);

// 5. AddExtensionDaysModal disables submit when extension day count is invalid
const extensionModalSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/AddExtensionDaysModal.jsx"),
  "utf8"
);
assert.match(extensionModalSource, /noValidate/);
assert.match(extensionModalSource, /disabled=\{isSubmitting \|\| !isCountValid\}/);

// 6. Global CSS sets color-scheme: dark so native date picker icons stay visible in dark mode
const indexCssSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/index.css"),
  "utf8"
);
assert.match(indexCssSource, /color-scheme:\s*dark;/);

// 7. ScheduleRefreshButton gives visible spin + checkmark feedback across screens 1-4
const refreshBtnSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/ScheduleRefreshButton.jsx"),
  "utf8"
);
assert.match(refreshBtnSource, /MIN_SPIN_MS/);
assert.match(refreshBtnSource, /justRefreshed/);
for (const relPath of [
  "src/pages/schedules/ScheduleDashboard.jsx",
  "src/pages/schedules/ScheduleDetails.jsx",
  "src/pages/schedules/ShootingDayOverview.jsx",
  "src/pages/schedules/DepartmentEstimateEditor.jsx",
  "src/components/schedules/ScheduleRevisionsModal.jsx",
]) {
  const src = readFileSync(path.join(FRONTEND_ROOT, relPath), "utf8");
  assert.match(src, /ScheduleRefreshButton/);
}

// 8. Screen 3 ShootingInfoModals disable Save when no changes are made
const shootingInfoSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/ShootingInfoModals.jsx"),
  "utf8"
);
assert.match(shootingInfoSource, /disabled=\{isSubmitting \|\| !hasChanges\}/);
assert.equal((shootingInfoSource.match(/hasChanges=\{hasChanges\}/g) || []).length, 5);
assert.equal((shootingInfoSource.match(/disabled=\{isSubmitting \|\| !canAddRow\}/g) || []).length, 4);
assert.equal((shootingInfoSource.match(/<ScheduleDeleteConfirmModal/g) || []).length, 4);

// 9. Screen 4 Department Notes Save button disables when no changes are made
const editorSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/pages/schedules/DepartmentEstimateEditor.jsx"),
  "utf8"
);
assert.match(editorSource, /hasNotesChanges/);
assert.match(editorSource, /!hasNotesChanges/);
assert.match(editorSource, /filteredDepartments/);
assert.match(editorSource, /No matching departments, subcategories, or items/);

// 10. Screen 4 uses ScheduleDeleteConfirmModal across all delete actions (no window.confirm)
const deptCardSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/DayDepartmentEstimateCard.jsx"),
  "utf8"
);
assert.match(deptCardSource, /<ScheduleDeleteConfirmModal/);
assert.doesNotMatch(deptCardSource, /window\.confirm/);
assert.match(deptCardSource, /disabled=\{removeDeptMutation\.isPending \|\| hasActiveItems\}/);
assert.match(deptCardSource, /hasSharedSubItem/);

const sharedCostsSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/SharedCostsModal.jsx"),
  "utf8"
);
assert.match(sharedCostsSource, /<ScheduleDeleteConfirmModal/);
assert.doesNotMatch(sharedCostsSource, /window\.confirm/);

// 11. AddDayDepartmentModal renders 3-col responsive grid, Already Added disabled cards, and search filtering
const addDeptModalSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/AddDayDepartmentModal.jsx"),
  "utf8"
);
assert.match(addDeptModalSource, /const query = search\.trim\(\)\.toLowerCase\(\);/);
assert.match(addDeptModalSource, /searchableText\.includes\(query\)/);
assert.match(addDeptModalSource, /grid-cols-1 gap-2 overflow-y-auto.*sm:grid-cols-2 lg:grid-cols-3/);
assert.match(addDeptModalSource, /Already Added/);
assert.match(addDeptModalSource, /disabled=\{busy \|\| isAdded\}/);
assert.match(addDeptModalSource, /No departments found/);

// 12. Screen 4 UI contracts: 3 tabs (no Production Estimates), Workflow A + B, Shared Costs, Zero Purple
assert.match(editorSource, /Department Estimates/);
assert.doesNotMatch(editorSource, /Production Estimates/);
assert.doesNotMatch(editorSource, /PeriodCostsSection/);
assert.doesNotMatch(editorSource, /Add Period Cost/);
assert.match(editorSource, /Shared Costs/);
assert.match(editorSource, /Revision History/);
assert.match(editorSource, /<AddDayDepartmentModal/);
assert.match(deptCardSource, /Add for Multiple Days/);
assert.doesNotMatch(deptCardSource, /Add Production Estimate/);
assert.match(deptCardSource, /Repeat to Other Days/);

const repeatModalSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/RepeatEstimateItemModal.jsx"),
  "utf8"
);
assert.match(repeatModalSource, /source_estimate_item_id:\s*Number\(sourceItem\.id\)/);
assert.match(repeatModalSource, /include_amounts:\s*Boolean\(includeAmounts\)/);
assert.match(repeatModalSource, /else if \(isWorkflowB\)/);
assert.match(repeatModalSource, /payload\.shooting_day_ids = rangeTargetIds;/);
assert.match(repeatModalSource, /payload\.starting_day_id = Number\(startingDayId\);/);

for (const screen4File of [
  "src/pages/schedules/DepartmentEstimateEditor.jsx",
  "src/pages/schedules/ScheduleDetails.jsx",
  "src/components/schedules/ScheduleSummaryTab.jsx",
  "src/components/schedules/DayDepartmentEstimateCard.jsx",
  "src/components/schedules/RepeatEstimateItemModal.jsx",
  "src/components/schedules/Screen4TabViews.jsx",
  "src/components/schedules/ScheduleRevisionsModal.jsx",
  "src/utils/scheduleUtils.js",
]) {
  const src = readFileSync(path.join(FRONTEND_ROOT, screen4File), "utf8");
  assert.doesNotMatch(src, /\b(purple|violet|indigo|fuchsia)-/);
}

// 13. Screen 2 Summary cleanly shows Shooting Day Estimates + Shared Costs + Schedule Total (no Period Costs)
const summaryTabSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/ScheduleSummaryTab.jsx"),
  "utf8"
);
assert.match(summaryTabSource, /Shooting Day Estimates/);
assert.doesNotMatch(summaryTabSource, /Production Period Estimates/);
assert.doesNotMatch(summaryTabSource, /Production Period & One-Time Estimates/);
assert.match(summaryTabSource, /Shared Costs \(Package Total\)/);
assert.match(summaryTabSource, /Schedule Total/);
assert.doesNotMatch(detailsSource, /ExtensionImpactModal/);
assert.match(detailsSource, /sharedCosts=\{sharedCosts\}/);

// 15. Screen 4 Day Switcher matches canonical App.jsx route /schedule/:scheduleId/days/:dayId/estimate
const appSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/App.jsx"),
  "utf8"
);
assert.match(appSource, /path="\/schedule\/:scheduleId\/days\/:dayId\/estimate"/);
assert.match(editorSource, /navigate\(`\/schedule\/\$\{scheduleId\}\/days\/\$\{prevDay\.id\}\/estimate`\)/);
assert.match(editorSource, /navigate\(`\/schedule\/\$\{scheduleId\}\/days\/\$\{nextDay\.id\}\/estimate`\)/);
assert.doesNotMatch(editorSource, /\/days\/\$\{(?:prevDay|nextDay)\.id\}\/estimates/);

// 16. Screen 4 full main spreadsheet + compact collapsible right rail & Expand/Collapse All
assert.match(editorSource, /grid-cols-\[minmax\(0,1fr\)_300px\]/);
assert.match(editorSource, /isSummaryCollapsed/);
assert.match(editorSource, /Hide Summary/);
assert.match(editorSource, /Show Summary/);
assert.match(editorSource, /Expand All/);
assert.match(editorSource, /Collapse All/);
assert.doesNotMatch(deptCardSource, /setLastAddItemSignal/);

// 17. Separate Hire and Batta Layouts & Persistent Custom Fields (+ Add Field)
const scheduleUtilsSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/utils/scheduleUtils.js"),
  "utf8"
);
assert.match(scheduleUtilsSource, /detectSubcategoryLayout/);
assert.match(scheduleUtilsSource, /BATTA_STANDARD_ALLOWANCES/);
assert.match(scheduleUtilsSource, /extractBattaAllowances/);
assert.match(scheduleUtilsSource, /buildBattaComponentsPayload/);

const {
  detectSubcategoryLayout,
  computeEstimateItemPreview,
  buildBattaComponentsPayload,
  SUBCATEGORY_LAYOUT_OPTIONS,
  STANDARD_CALCULATION_MODE_OPTIONS,
} = await import("../src/utils/scheduleUtils.js");

assert.deepEqual(
  SUBCATEGORY_LAYOUT_OPTIONS.map((o) => o.value),
  ["HIRE", "BATTA", "STANDARD"]
);
assert.deepEqual(
  STANDARD_CALCULATION_MODE_OPTIONS.map((o) => o.value),
  ["FIXED", "QUANTITY_RATE", "DAYS_RATE", "HOURS_RATE"]
);

assert.equal(detectSubcategoryLayout({ name: "Camera Hire" }), "HIRE");
assert.equal(detectSubcategoryLayout({ name: "Camera Batta" }), "BATTA");
assert.equal(detectSubcategoryLayout({ name: "Diesel & Fuel" }), "STANDARD");
assert.equal(detectSubcategoryLayout({ name: "Generator Maintenance" }), "STANDARD");
assert.equal(
  detectSubcategoryLayout({ name: "Custom Rental", effective_layout: "STANDARD" }),
  "STANDARD"
);
assert.equal(
  detectSubcategoryLayout({ name: "Drone Rig", layout_type: "HIRE" }),
  "HIRE"
);
assert.equal(
  detectSubcategoryLayout({ name: "Unit Crew", effective_layout: "BATTA" }),
  "BATTA"
);

// Batta math check: (1.5 * 4000) + 200 + 120 + 300 = 6620 (allowances not multiplied by 1.5)
const { extractBattaAllowances } = await import("../src/utils/scheduleUtils.js");
const extractedLegacy = extractBattaAllowances([
  { component_type: "CONVEYANCE", label: "Conveyance", amount: "200.00" },
  { component_type: "BREAKFAST", label: "BF Without", amount: "0.00" },
  { component_type: "LUNCH", label: "Lunch Allowance", amount: "120.00" },
]);
assert.equal(extractedLegacy.conveyance, "200");
assert.equal(extractedLegacy.extraComponents.length, 1);

const battaPreview = computeEstimateItemPreview({
  calculationMode: "MULTI_COMPONENT",
  baseMode: "CALL_SHEET_RATE",
  quantity: "1.5",
  rate: "4000",
  components: buildBattaComponentsPayload({
    conveyance: extractedLegacy.conveyance,
    extraComponents: extractedLegacy.extraComponents,
  }),
  customFields: [{ key: "cf_night_allowance", label: "Night Allowance", effect: "ADDITIVE" }],
  customFieldValues: { cf_night_allowance: "300" },
});
assert.equal(battaPreview.baseAmount, 6000);
assert.equal(battaPreview.componentsTotal, 320);
assert.equal(battaPreview.customFieldsDelta, 300);
assert.equal(battaPreview.estimatedAmount, 6620);

const hirePreview = computeEstimateItemPreview({
  calculationMode: "QUANTITY_RATE",
  quantity: "1",
  rate: "15000",
  customFields: [
    { key: "cf_rental_days", label: "Rental Days", effect: "INFO" },
    { key: "cf_transport", label: "Transport", effect: "ADDITIVE" },
    { key: "cf_discount", label: "Discount", effect: "DEDUCTION" },
  ],
  customFieldValues: {
    cf_rental_days: "3",
    cf_transport: "500",
    cf_discount: "200",
  },
});
assert.equal(hirePreview.estimatedAmount, 15300);
assert.equal(hirePreview.isNegativeTotal, false);
assert.equal(hirePreview.validationError, null);

// Custom deduction exceeding base/components must match backend validation (never clamp to 0)
assert.doesNotMatch(scheduleUtilsSource, /Math\.max\(\s*0,/);

const hireExceedingDeduction = computeEstimateItemPreview({
  calculationMode: "QUANTITY_RATE",
  quantity: "1",
  rate: "1000",
  customFields: [{ key: "cf_discount", label: "Discount", effect: "DEDUCTION" }],
  customFieldValues: { cf_discount: "1500" },
});
assert.equal(hireExceedingDeduction.estimatedAmount, -500);
assert.equal(hireExceedingDeduction.isNegativeTotal, true);
assert.equal(hireExceedingDeduction.maxAllowedDeduction, 1000);
assert.match(hireExceedingDeduction.validationError, /cannot exceed the base estimate amount/i);

const battaExceedingDeduction = computeEstimateItemPreview({
  calculationMode: "MULTI_COMPONENT",
  baseMode: "CALL_SHEET_RATE",
  quantity: "1",
  rate: "1000",
  components: buildBattaComponentsPayload({ conveyance: "200" }),
  customFields: [{ key: "cf_penalty", label: "Penalty", effect: "DEDUCTION" }],
  customFieldValues: { cf_penalty: "1500" },
});
assert.equal(battaExceedingDeduction.estimatedAmount, -300);
assert.equal(battaExceedingDeduction.isNegativeTotal, true);
assert.equal(battaExceedingDeduction.maxAllowedDeduction, 1200);
assert.match(battaExceedingDeduction.validationError, /cannot exceed the base amount and allowances/i);

const additionOffsetPreview = computeEstimateItemPreview({
  calculationMode: "FIXED",
  fixedAmount: "1000",
  customFields: [
    { key: "cf_extra", label: "Extra", effect: "ADDITIVE" },
    { key: "cf_discount", label: "Discount", effect: "DEDUCTION" },
  ],
  customFieldValues: { cf_extra: "500", cf_discount: "1200" },
});
assert.equal(additionOffsetPreview.estimatedAmount, 300);
assert.equal(additionOffsetPreview.isNegativeTotal, false);
assert.equal(additionOffsetPreview.validationError, null);

const customFieldModalSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/SubcategoryCustomFieldModal.jsx"),
  "utf8"
);
assert.doesNotMatch(customFieldModalSource, /\b(purple|violet|indigo|fuchsia)-/);
assert.match(customFieldModalSource, /Add Field/);
assert.match(customFieldModalSource, /Breakfast Allowance/);
assert.match(customFieldModalSource, /Petrol/);
assert.match(deptCardSource, /renderHireTable/);
assert.match(deptCardSource, /renderBattaTable/);
assert.match(deptCardSource, /isNegativeTotal/);
assert.match(deptCardSource, /targetAddSubcategory/);
assert.match(deptCardSource, /Add Estimate</);
assert.doesNotMatch(deptCardSource, /Add Estimate Item/);
assert.doesNotMatch(editorSource, /Add Estimate Item/);
assert.match(editorSource, /isCompactColumns=\{!isSummaryCollapsed\}/);
assert.match(deptCardSource, /showAllCols = !isCompactColumns/);
assert.doesNotMatch(deptCardSource, /BF Without|L Without|DIN Without/);
assert.doesNotMatch(deptCardSource, /Fields \(/);
assert.match(deptCardSource, /Per Call Sheet/);
assert.match(deptCardSource, /Conveyance/);
assert.match(deptCardSource, /overflow-x-auto/);
const itemModalSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/EstimateItemModal.jsx"),
  "utf8"
);
assert.doesNotMatch(itemModalSource, /\b(purple|violet|indigo|fuchsia)-/);
assert.doesNotMatch(itemModalSource, /BF Without|L Without|DIN Without/);
assert.match(itemModalSource, /useState\(false\)/);
assert.match(itemModalSource, /preview\.isNegativeTotal/);
assert.match(itemModalSource, /Person Batta Layout/);
assert.match(itemModalSource, /Equipment Hire Layout/);
assert.match(itemModalSource, /Standard Layout/);
assert.match(itemModalSource, /STANDARD_CALCULATION_MODE_OPTIONS/);
assert.match(itemModalSource, /Add Field/);

const addSubModalSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/AddDaySubcategoryModal.jsx"),
  "utf8"
);
assert.doesNotMatch(addSubModalSource, /\b(purple|violet|indigo|fuchsia)-/);
assert.match(addSubModalSource, /SUBCATEGORY_LAYOUT_OPTIONS/);
assert.match(addSubModalSource, /layout_type:\s*newCustomLayout/);
assert.doesNotMatch(addSubModalSource, /"AUTO"/);
assert.match(deptCardSource, /"Standard"/);
assert.match(deptCardSource, /Add Person/);
assert.match(deptCardSource, /Add Item/);

// 18. Shared Cost Custom Fields (Additive + Deduction + Info) & Live Preview
const { computeSharedCostPreview } = await import("../src/utils/scheduleUtils.js");
const scValid = computeSharedCostPreview({
  baseAmount: "20000",
  customFields: [
    { key: "cf_transport", label: "Additional Charges", effect: "ADDITIVE" },
    { key: "cf_discount", label: "Discount", effect: "DEDUCTION" },
    { key: "cf_note", label: "Vendor Note", effect: "INFO" },
  ],
  customFieldValues: {
    cf_transport: "1000",
    cf_discount: "500",
    cf_note: "PO-9981",
  },
});
assert.equal(scValid.baseAmount, 20000);
assert.equal(scValid.additionsTotal, 1000);
assert.equal(scValid.deductionsTotal, 500);
assert.equal(scValid.finalAmount, 20500);
assert.equal(scValid.isNegativeTotal, false);
assert.equal(scValid.validationError, null);

const scNegative = computeSharedCostPreview({
  baseAmount: "1000",
  customFields: [
    { key: "cf_add", label: "Transport", effect: "ADDITIVE" },
    { key: "cf_disc", label: "Discount", effect: "DEDUCTION" },
  ],
  customFieldValues: { cf_add: "200", cf_disc: "1500" },
});
assert.equal(scNegative.finalAmount, -300);
assert.equal(scNegative.isNegativeTotal, true);
assert.equal(scNegative.maxAllowedDeduction, 1200);
assert.match(scNegative.validationError, /cannot exceed the shared cost base amount and additions/i);

const sharedModalSource = readFileSync(
  path.join(FRONTEND_ROOT, "src/components/schedules/SharedCostsModal.jsx"),
  "utf8"
);
assert.doesNotMatch(sharedModalSource, /\b(purple|violet|indigo|fuchsia)-/);
assert.match(sharedModalSource, /computeSharedCostPreview/);
assert.match(sharedModalSource, /Custom Fields/);
assert.match(sharedModalSource, /Final Shared Cost Preview/);
assert.match(sharedModalSource, /sharedPreview\.isNegativeTotal/);

// 19. Shared Cost 4 Pricing Methods (Package, Per Shooting Day, Per Rental Day, Qty × Rate)
const {
  SHARED_COST_PRICING_METHOD_OPTIONS,
  formatSharedCostPricingSummary,
} = await import("../src/utils/scheduleUtils.js");

assert.deepEqual(
  SHARED_COST_PRICING_METHOD_OPTIONS.map((o) => o.value),
  ["TOTAL_PACKAGE", "PER_SHOOTING_DAY", "PER_RENTAL_DAY", "QUANTITY_RATE"]
);

// 19A. PER_SHOOTING_DAY: ₹10,000 × 5 days + 1,000 - 500 = 50,500; day count change to 3 days -> 30,500
const scShoot5 = computeSharedCostPreview({
  pricingMethod: "PER_SHOOTING_DAY",
  ratePerUnit: "10000",
  selectedShootingDaysCount: 5,
  customFields: [
    { key: "cf_add", label: "Transport", effect: "ADDITIVE" },
    { key: "cf_disc", label: "Discount", effect: "DEDUCTION" },
  ],
  customFieldValues: { cf_add: "1000", cf_disc: "500" },
});
assert.equal(scShoot5.baseAmount, 50000);
assert.equal(scShoot5.finalAmount, 50500);

const scShoot3 = computeSharedCostPreview({
  pricingMethod: "PER_SHOOTING_DAY",
  ratePerUnit: "10000",
  selectedShootingDaysCount: 3,
  customFields: [
    { key: "cf_add", label: "Transport", effect: "ADDITIVE" },
    { key: "cf_disc", label: "Discount", effect: "DEDUCTION" },
  ],
  customFieldValues: { cf_add: "1000", cf_disc: "500" },
});
assert.equal(scShoot3.baseAmount, 30000);
assert.equal(scShoot3.finalAmount, 30500);

// 19B. PER_RENTAL_DAY: 8.5 chargeable rental days × ₹5,000 (independent of 3 shoot days) = ₹42,500
const scRentalFrac = computeSharedCostPreview({
  pricingMethod: "PER_RENTAL_DAY",
  chargeableDays: "8.5",
  ratePerUnit: "5000",
  selectedShootingDaysCount: 3,
  customFields: [{ key: "cf_t", label: "Travel", effect: "ADDITIVE" }],
  customFieldValues: { cf_t: "1500" },
});
assert.equal(scRentalFrac.baseAmount, 42500);
assert.equal(scRentalFrac.finalAmount, 44000);

// 19C. QUANTITY_RATE: 12.5 units × ₹400 + 500 = 5,500
const scQtyRate = computeSharedCostPreview({
  pricingMethod: "QUANTITY_RATE",
  quantity: "12.5",
  ratePerUnit: "400",
  customFields: [{ key: "cf_b", label: "Batteries", effect: "ADDITIVE" }],
  customFieldValues: { cf_b: "500" },
});
assert.equal(scQtyRate.baseAmount, 5000);
assert.equal(scQtyRate.finalAmount, 5500);

// 19D. Negative check under PER_RENTAL_DAY
const scRentalNeg = computeSharedCostPreview({
  pricingMethod: "PER_RENTAL_DAY",
  chargeableDays: "2",
  ratePerUnit: "1000",
  customFields: [{ key: "cf_d", label: "Discount", effect: "DEDUCTION" }],
  customFieldValues: { cf_d: "2500" },
});
assert.equal(scRentalNeg.finalAmount, -500);
assert.equal(scRentalNeg.isNegativeTotal, true);

// 19E. Formatting summaries & modal assertions
assert.match(
  formatSharedCostPricingSummary({
    pricing_method: "PER_RENTAL_DAY",
    chargeable_days: "8.50",
    rate_per_unit: "5000.00",
  }),
  /8\.5 rental days/
);
assert.match(
  formatSharedCostPricingSummary({
    pricing_method: "QUANTITY_RATE",
    quantity: "12.00",
    unit: "Walkie Sets",
    rate_per_unit: "350.00",
  }),
  /12 Walkie Sets/
);
assert.match(sharedModalSource, /SHARED_COST_PRICING_METHOD_OPTIONS/);
assert.match(sharedModalSource, /formatSharedCostPricingSummary/);
assert.match(sharedModalSource, /Pricing Method/);
assert.match(sharedModalSource, /Chargeable Rental Days/);
assert.match(sharedModalSource, /Rate Per Shooting Day/);
assert.doesNotMatch(sharedModalSource, /\b(purple|violet|indigo|fuchsia)-/);

console.log("ALL SCHEDULE FRONTEND REGRESSION ASSERTIONS PASSED");
