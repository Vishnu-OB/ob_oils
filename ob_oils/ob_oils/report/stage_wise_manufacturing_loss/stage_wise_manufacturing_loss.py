import frappe
from frappe import _
from frappe.utils import flt

from ob_oils.overrides.utils import get_settings


def execute(filters=None):
	filters = frappe._dict(filters or {})
	data = get_data(filters)
	return get_columns(), data, None, get_chart(data)


def get_columns():
	return [
		{"label": _("Posting Date"), "fieldname": "posting_date", "fieldtype": "Date", "width": 100},
		{"label": _("Work Order"), "fieldname": "work_order", "fieldtype": "Link", "options": "Work Order", "width": 140},
		{"label": _("Stage / Operation"), "fieldname": "stage", "fieldtype": "Data", "width": 150},
		{"label": _("Reference Type"), "fieldname": "ref_doctype", "fieldtype": "Data", "width": 100},
		{"label": _("Reference"), "fieldname": "ref_name", "fieldtype": "Dynamic Link", "options": "ref_doctype", "width": 135},
		{"label": _("Output Item"), "fieldname": "item_code", "fieldtype": "Link", "options": "Item", "width": 155},
		{"label": _("Input Qty (Kg)"), "fieldname": "input_qty", "fieldtype": "Float", "width": 115},
		{"label": _("Output Qty"), "fieldname": "output_qty", "fieldtype": "Float", "width": 105},
		{"label": _("UOM"), "fieldname": "uom", "fieldtype": "Link", "options": "UOM", "width": 70},
		{"label": _("Oil Cake (Kg)"), "fieldname": "oil_cake_kg", "fieldtype": "Float", "width": 110},
		{"label": _("Material Loss (Kg)"), "fieldname": "loss_qty", "fieldtype": "Float", "width": 130},
		{"label": _("Loss %"), "fieldname": "loss_pct", "fieldtype": "Percent", "width": 90},
		{"label": _("Loss Reason"), "fieldname": "loss_reason", "fieldtype": "Data", "width": 150},
		{"label": _("Alert Status"), "fieldname": "alert_status", "fieldtype": "Data", "width": 110},
	]


def _status_label(loss_pct: float, limit: float) -> str:
	if loss_pct <= 0:
		return "Zero Loss"
	if limit > 0 and loss_pct > limit:
		return "Exceeds Limit"
	return "Within Limit"


def get_data(filters):
	limit = flt(get_settings().max_process_loss_percentage)
	rows = []

	jc_conds = ["jc.docstatus = 1"]
	values = {}
	if filters.get("company"):
		jc_conds.append("jc.company = %(company)s")
		values["company"] = filters.company
	if filters.get("work_order"):
		jc_conds.append("jc.work_order = %(work_order)s")
		values["work_order"] = filters.work_order
	if filters.get("from_date"):
		jc_conds.append("jc.posting_date >= %(from_date)s")
		values["from_date"] = filters.from_date
	if filters.get("to_date"):
		jc_conds.append("jc.posting_date <= %(to_date)s")
		values["to_date"] = filters.to_date

	for jc in frappe.db.sql(
		f"""
		SELECT
			jc.posting_date, jc.work_order, jc.operation AS stage, jc.name AS ref_name,
			jc.production_item AS item_code, jc.stock_uom AS uom,
			jc.for_quantity, jc.total_completed_qty, jc.process_loss_qty,
			jc.ob_issued_material_qty, jc.ob_oil_output_qty, jc.ob_oil_cake_qty,
			jc.ob_material_loss_qty, jc.ob_material_loss_pct, jc.ob_loss_reason
		FROM `tabJob Card` jc
		WHERE {" AND ".join(jc_conds)}
		ORDER BY jc.posting_date DESC, jc.sequence_id ASC
		""",
		values,
		as_dict=True,
	):
		loss_qty = flt(jc.ob_material_loss_qty) or flt(jc.process_loss_qty)
		input_qty = flt(jc.ob_issued_material_qty) or flt(jc.for_quantity)
		output_qty = flt(jc.ob_oil_output_qty) or flt(jc.total_completed_qty)
		loss_pct = flt(jc.ob_material_loss_pct) or (
			flt((loss_qty / input_qty) * 100.0, 2) if input_qty > 0 and loss_qty > 0 else 0.0
		)
		rows.append(
			{
				"posting_date": jc.posting_date,
				"work_order": jc.work_order,
				"stage": jc.stage,
				"ref_doctype": "Job Card",
				"ref_name": jc.ref_name,
				"item_code": jc.item_code,
				"input_qty": flt(input_qty, 3),
				"output_qty": flt(output_qty, 3),
				"uom": jc.uom,
				"oil_cake_kg": flt(jc.ob_oil_cake_qty, 3),
				"loss_qty": flt(loss_qty, 3),
				"loss_pct": loss_pct,
				"loss_reason": jc.ob_loss_reason or "-",
				"alert_status": _status_label(loss_pct, limit),
			}
		)

	se_conds = ["se.docstatus = 1", "se.purpose = 'Manufacture'"]
	if filters.get("company"):
		se_conds.append("se.company = %(company)s")
	if filters.get("work_order"):
		se_conds.append("se.work_order = %(work_order)s")
	if filters.get("from_date"):
		se_conds.append("se.posting_date >= %(from_date)s")
	if filters.get("to_date"):
		se_conds.append("se.posting_date <= %(to_date)s")

	for se in frappe.db.sql(
		f"""
		SELECT
			se.posting_date, se.work_order, se.name AS ref_name,
			sed.item_code, it.ob_processing_stage AS stage, sed.stock_uom AS uom,
			sed.transfer_qty AS output_qty, se.process_loss_qty,
			se.ob_oil_cake_qty, se.ob_actual_loss_pct, se.ob_loss_reason,
			bom.quantity AS bom_output_qty
		FROM `tabStock Entry` se
		INNER JOIN `tabStock Entry Detail` sed ON sed.parent = se.name AND sed.is_finished_item = 1
		INNER JOIN `tabItem` it ON it.name = sed.item_code
		LEFT JOIN `tabBOM` bom ON bom.name = se.bom_no
		WHERE {" AND ".join(se_conds)}
		ORDER BY se.posting_date DESC, se.creation DESC
		""",
		values,
		as_dict=True,
	):
		raw_kg = sum(
			flt(q)
			for q in frappe.get_all(
				"Stock Entry Detail",
				filters={"parent": se.ref_name, "s_warehouse": ("is", "set"), "stock_uom": "Kg"},
				pluck="transfer_qty",
			)
		)
		cake = flt(se.ob_oil_cake_qty, 3)
		loss_qty = flt(se.process_loss_qty, 3)
		if raw_kg > 0 and se.uom == "Kg" and cake > 0:
			loss_qty = max(loss_qty, max(0.0, flt(raw_kg - flt(se.output_qty) - cake, 3)))
		elif raw_kg > 0 and se.uom == "Kg" and flt(se.bom_output_qty) > 0:
			# For Cleaning/Filtration where expected BOM already accounts for dust/sediment loss
			bom_in = sum(
				flt(q)
				for q in frappe.get_all(
					"BOM Item", filters={"parent": frappe.db.get_value("Stock Entry", se.ref_name, "bom_no"), "stock_uom": "Kg"}, pluck="stock_qty"
				)
			)
			if bom_in > 0 and raw_kg > flt(se.output_qty) and loss_qty == 0:
				loss_qty = flt(raw_kg - flt(se.output_qty), 3)
		loss_pct = flt(se.ob_actual_loss_pct) or (
			flt((loss_qty / raw_kg) * 100.0, 2) if raw_kg > 0 and loss_qty > 0 else 0.0
		)
		rows.append(
			{
				"posting_date": se.posting_date,
				"work_order": se.work_order,
				"stage": se.stage or "Manufacture",
				"ref_doctype": "Stock Entry",
				"ref_name": se.ref_name,
				"item_code": se.item_code,
				"input_qty": flt(raw_kg, 3),
				"output_qty": flt(se.output_qty, 3),
				"uom": se.uom,
				"oil_cake_kg": cake,
				"loss_qty": loss_qty,
				"loss_pct": loss_pct,
				"loss_reason": se.ob_loss_reason or "-",
				"alert_status": _status_label(loss_pct, limit),
			}
		)
	return rows


def get_chart(data):
	by_stage: dict[str, float] = {}
	for row in data:
		if row["ref_doctype"] == "Stock Entry":
			by_stage[row["stage"]] = by_stage.get(row["stage"], 0.0) + flt(row["loss_qty"])
	if not by_stage:
		return None
	return {
		"data": {
			"labels": list(by_stage.keys()),
			"datasets": [{"name": _("Material Loss (Kg)"), "values": list(by_stage.values())}],
		},
		"type": "bar",
		"colors": ["#DC2626"],
	}
