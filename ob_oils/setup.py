import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

LOSS_REASON_OPTIONS = (
	"\nMoisture / Dust Loss\nStone / Foreign Matter\nExpeller Cake Loss"
	"\nFiltration Sediment\nSpillage / Leakage\nQuality Rejection\nPacking Damage\nOther"
)

CUSTOM_FIELDS = {
	"Item": [
		{
			"fieldname": "ob_oils_section",
			"fieldtype": "Section Break",
			"label": "Oil Specifications & Conversion",
			"insert_after": "description",
			"collapsible": 1,
			"module": "OB Oils",
		},
		{
			"fieldname": "ob_oil_type",
			"fieldtype": "Select",
			"label": "Oil Type",
			"options": "\nGroundnut\nSesame\nCoconut\nSunflower\nOther\nNot Applicable",
			"insert_after": "ob_oils_section",
			"module": "OB Oils",
		},
		{
			"fieldname": "ob_processing_stage",
			"fieldtype": "Select",
			"label": "Processing Stage",
			"options": (
				"\nRaw Seed / Kernel\nCleaned Seed\nCrude Oil\nFiltered Oil"
				"\nPacked Finished Oil\nOil Cake (By-Product)\nPacking Material\nScrap / Waste"
			),
			"insert_after": "ob_oil_type",
			"module": "OB Oils",
		},
		{
			"fieldname": "ob_oil_density_kg_per_l",
			"fieldtype": "Float",
			"label": "Oil Density (Kg/Litre)",
			"precision": "4",
			"non_negative": 1,
			"insert_after": "ob_processing_stage",
			"module": "OB Oils",
		},
		{
			"fieldname": "ob_pack_size_litres",
			"fieldtype": "Float",
			"label": "Pack Volume (Litres)",
			"precision": "3",
			"non_negative": 1,
			"insert_after": "ob_oil_density_kg_per_l",
			"module": "OB Oils",
		},
		{
			"fieldname": "ob_net_oil_weight_kg",
			"fieldtype": "Float",
			"label": "Net Oil Weight (Kg)",
			"precision": "4",
			"read_only": 1,
			"insert_after": "ob_pack_size_litres",
			"module": "OB Oils",
		},
	],
	"Warehouse": [
		{
			"fieldname": "ob_oils_tank_section",
			"fieldtype": "Section Break",
			"label": "Oil Tank Configuration",
			"insert_after": "is_rejected_warehouse",
			"collapsible": 1,
			"module": "OB Oils",
		},
		{
			"fieldname": "ob_is_oil_tank",
			"fieldtype": "Check",
			"label": "Is Oil Storage Tank",
			"default": "0",
			"insert_after": "ob_oils_tank_section",
			"module": "OB Oils",
		},
		{
			"fieldname": "ob_tank_capacity_kg",
			"fieldtype": "Float",
			"label": "Tank Capacity (Kg)",
			"non_negative": 1,
			"depends_on": "eval:doc.ob_is_oil_tank",
			"insert_after": "ob_is_oil_tank",
			"module": "OB Oils",
		},
		{
			"fieldname": "ob_tank_oil_stage",
			"fieldtype": "Select",
			"label": "Tank Oil Stage",
			"options": "\nCrude Oil\nFiltered Oil",
			"depends_on": "eval:doc.ob_is_oil_tank",
			"insert_after": "ob_tank_capacity_kg",
			"module": "OB Oils",
		},
	],
	"BOM": [
		{
			"fieldname": "ob_expected_oil_yield_pct",
			"fieldtype": "Percent",
			"label": "Expected Oil Yield %",
			"read_only": 1,
			"insert_after": "quantity",
			"module": "OB Oils",
		},
	],
	"Work Order": [
		{
			"fieldname": "ob_expected_oil_yield_pct",
			"fieldtype": "Percent",
			"label": "Expected Oil Yield %",
			"fetch_from": "bom_no.ob_expected_oil_yield_pct",
			"read_only": 1,
			"insert_after": "bom_no",
			"module": "OB Oils",
		},
	],
	"Batch": [
		{
			"fieldname": "ob_source_batch_no",
			"fieldtype": "Link",
			"label": "Source Material Batch",
			"options": "Batch",
			"insert_after": "parent_batch",
			"module": "OB Oils",
		},
		{
			"fieldname": "ob_supplier_batch_no",
			"fieldtype": "Data",
			"label": "Supplier Batch Reference",
			"insert_after": "supplier",
			"module": "OB Oils",
		},
	],
	"Job Card": [
		{
			"fieldname": "ob_batch_no",
			"fieldtype": "Link",
			"label": "Material / Output Batch",
			"options": "Batch",
			"insert_after": "quality_inspection",
			"module": "OB Oils",
		},
		{
			"fieldname": "ob_oils_yield_section",
			"fieldtype": "Section Break",
			"label": "Oil Yield & Material Loss",
			"insert_after": "process_loss_qty",
			"module": "OB Oils",
		},
		{
			"fieldname": "ob_issued_material_qty",
			"fieldtype": "Float",
			"label": "Raw Material Input Qty (Kg)",
			"default": "0",
			"non_negative": 1,
			"insert_after": "ob_oils_yield_section",
			"module": "OB Oils",
		},
		{
			"fieldname": "ob_oil_output_qty",
			"fieldtype": "Float",
			"label": "Actual Oil Output Qty (Kg)",
			"default": "0",
			"non_negative": 1,
			"insert_after": "ob_issued_material_qty",
			"module": "OB Oils",
		},
		{
			"fieldname": "ob_oil_cake_qty",
			"fieldtype": "Float",
			"label": "Actual Oil Cake Qty (Kg)",
			"default": "0",
			"non_negative": 1,
			"insert_after": "ob_oil_output_qty",
			"module": "OB Oils",
		},
		{
			"fieldname": "ob_col_break_oils",
			"fieldtype": "Column Break",
			"insert_after": "ob_oil_cake_qty",
			"module": "OB Oils",
		},
		{
			"fieldname": "ob_material_loss_qty",
			"fieldtype": "Float",
			"label": "Material Loss Qty (Kg)",
			"default": "0",
			"non_negative": 1,
			"insert_after": "ob_col_break_oils",
			"module": "OB Oils",
		},
		{
			"fieldname": "ob_loss_reason",
			"fieldtype": "Select",
			"label": "Loss Reason",
			"options": LOSS_REASON_OPTIONS,
			"mandatory_depends_on": "eval:(flt(doc.ob_material_loss_qty) > 0 || flt(doc.process_loss_qty) > 0)",
			"insert_after": "ob_material_loss_qty",
			"module": "OB Oils",
		},
		{
			"fieldname": "ob_actual_yield_pct",
			"fieldtype": "Percent",
			"label": "Actual Oil Yield %",
			"default": "0",
			"read_only": 1,
			"insert_after": "ob_loss_reason",
			"module": "OB Oils",
		},
		{
			"fieldname": "ob_material_loss_pct",
			"fieldtype": "Percent",
			"label": "Material Loss %",
			"default": "0",
			"read_only": 1,
			"insert_after": "ob_actual_yield_pct",
			"module": "OB Oils",
		},
	],
	"Stock Entry": [
		{
			"fieldname": "ob_loss_reason",
			"fieldtype": "Select",
			"label": "Loss / Wastage Reason",
			"options": LOSS_REASON_OPTIONS,
			"insert_after": "process_loss_qty",
			"module": "OB Oils",
		},
		{
			"fieldname": "ob_oil_cake_qty",
			"fieldtype": "Float",
			"label": "Oil Cake By-Product Qty (Kg)",
			"default": "0",
			"read_only": 1,
			"insert_after": "ob_loss_reason",
			"module": "OB Oils",
		},
		{
			"fieldname": "ob_oil_yield_pct",
			"fieldtype": "Percent",
			"label": "Actual Oil Yield %",
			"default": "0",
			"read_only": 1,
			"insert_after": "ob_oil_cake_qty",
			"module": "OB Oils",
		},
		{
			"fieldname": "ob_actual_loss_pct",
			"fieldtype": "Percent",
			"label": "Actual Process Loss %",
			"default": "0",
			"read_only": 1,
			"insert_after": "ob_oil_yield_pct",
			"module": "OB Oils",
		},
	],
}


def ensure_custom_fields():
	"""Create or update OB Oils custom fields and initialize settings defaults."""
	create_custom_fields(CUSTOM_FIELDS, update=True)
	ensure_default_settings()


def ensure_default_settings():
	"""Initialize OB Oils Settings defaults once."""
	if not frappe.db.exists("DocType", "OB Oils Settings"):
		return
	settings = frappe.get_single("OB Oils Settings")
	defaults = {
		"default_oil_density_kg_per_litre": 0.915,
		"max_process_loss_percentage": 3.0,
		"min_expected_oil_yield_percentage": 35.0,
		"block_rejected_warehouse_release": 1,
		"enforce_tank_capacity": 1,
		"enforce_qc_before_packing": 1,
		"notify_supervisor_on_excess_loss": 1,
	}
	changed = False
	for field, val in defaults.items():
		if settings.get(field) is None:
			settings.set(field, val)
			changed = True
	if not settings.supervisor_role and frappe.db.exists("Role", "Manufacturing Manager"):
		settings.supervisor_role = "Manufacturing Manager"
		changed = True
	if changed:
		settings.save(ignore_permissions=True)
