import frappe
from frappe import _
from frappe.utils import flt


def execute(filters=None):
	filters = frappe._dict(filters or {})
	return get_columns(), get_data(filters)


def get_columns():
	return [
		{"label": _("Posting Date"), "fieldname": "posting_date", "fieldtype": "Date", "width": 100},
		{"label": _("Stock Entry"), "fieldname": "stock_entry", "fieldtype": "Link", "options": "Stock Entry", "width": 140},
		{"label": _("Work Order"), "fieldname": "work_order", "fieldtype": "Link", "options": "Work Order", "width": 140},
		{"label": _("BOM"), "fieldname": "bom_no", "fieldtype": "Link", "options": "BOM", "width": 150},
		{"label": _("Output Oil Item"), "fieldname": "output_item", "fieldtype": "Link", "options": "Item", "width": 160},
		{"label": _("Input Consumed (Kg)"), "fieldname": "raw_input_kg", "fieldtype": "Float", "width": 135},
		{"label": _("Actual Oil (Kg)"), "fieldname": "actual_oil_kg", "fieldtype": "Float", "width": 120},
		{"label": _("Oil Cake (Kg)"), "fieldname": "oil_cake_kg", "fieldtype": "Float", "width": 115},
		{"label": _("Material Loss (Kg)"), "fieldname": "loss_kg", "fieldtype": "Float", "width": 125},
		{"label": _("Expected Yield %"), "fieldname": "expected_yield_pct", "fieldtype": "Percent", "width": 125},
		{"label": _("Actual Yield %"), "fieldname": "actual_yield_pct", "fieldtype": "Percent", "width": 115},
		{"label": _("Yield Variance %"), "fieldname": "yield_variance_pct", "fieldtype": "Percent", "width": 125},
		{"label": _("Loss %"), "fieldname": "loss_pct", "fieldtype": "Percent", "width": 95},
		{"label": _("Loss Reason"), "fieldname": "loss_reason", "fieldtype": "Data", "width": 150},
	]


def get_data(filters):
	conditions = ["se.docstatus = 1", "se.purpose = 'Manufacture'"]
	values = {}
	if filters.get("company"):
		conditions.append("se.company = %(company)s")
		values["company"] = filters.company
	if filters.get("work_order"):
		conditions.append("se.work_order = %(work_order)s")
		values["work_order"] = filters.work_order
	if filters.get("from_date"):
		conditions.append("se.posting_date >= %(from_date)s")
		values["from_date"] = filters.from_date
	if filters.get("to_date"):
		conditions.append("se.posting_date <= %(to_date)s")
		values["to_date"] = filters.to_date

	entries = frappe.db.sql(
		f"""
		SELECT
			se.name AS stock_entry, se.posting_date, se.work_order, se.bom_no,
			se.process_loss_qty, se.ob_loss_reason AS loss_reason,
			se.ob_oil_yield_pct, se.ob_oil_cake_qty, se.ob_actual_loss_pct,
			bom.item AS output_item, bom.ob_expected_oil_yield_pct AS expected_yield_pct
		FROM `tabStock Entry` se
		LEFT JOIN `tabBOM` bom ON bom.name = se.bom_no
		WHERE {" AND ".join(conditions)}
		ORDER BY se.posting_date DESC, se.creation DESC
		""",
		values,
		as_dict=True,
	)
	if not entries:
		return []

	names = [e.stock_entry for e in entries]
	items = frappe.db.sql(
		"""
		SELECT
			sed.parent, sed.item_code, sed.s_warehouse, sed.t_warehouse,
			sed.is_finished_item, sed.secondary_item_type, sed.transfer_qty, sed.stock_uom,
			it.ob_processing_stage
		FROM `tabStock Entry Detail` sed
		INNER JOIN `tabItem` it ON it.name = sed.item_code
		WHERE sed.parent IN %(names)s
		""",
		{"names": names},
		as_dict=True,
	)

	by_parent: dict[str, list] = {}
	for row in items:
		by_parent.setdefault(row.parent, []).append(row)

	result = []
	for e in entries:
		rows = by_parent.get(e.stock_entry, [])
		raw_in = sum(flt(r.transfer_qty) for r in rows if r.s_warehouse and not r.t_warehouse and r.stock_uom == "Kg")
		oil_out = sum(flt(r.transfer_qty) for r in rows if r.is_finished_item and r.stock_uom == "Kg")
		cake = sum(
			flt(r.transfer_qty)
			for r in rows
			if r.t_warehouse
			and not r.is_finished_item
			and (r.secondary_item_type == "By-Product" or r.ob_processing_stage == "Oil Cake (By-Product)")
		)
		if raw_in <= 0 or oil_out <= 0:
			continue
		loss_kg = max(flt(e.process_loss_qty), max(0.0, flt(raw_in - oil_out - cake, 3))) if cake > 0 else flt(e.process_loss_qty)
		actual_yield = flt((oil_out / raw_in) * 100.0, 2)
		expected_yield = flt(e.expected_yield_pct, 2)
		result.append(
			{
				"posting_date": e.posting_date,
				"stock_entry": e.stock_entry,
				"work_order": e.work_order,
				"bom_no": e.bom_no,
				"output_item": e.output_item,
				"raw_input_kg": flt(raw_in, 3),
				"actual_oil_kg": flt(oil_out, 3),
				"oil_cake_kg": flt(cake, 3),
				"loss_kg": flt(loss_kg, 3),
				"expected_yield_pct": expected_yield,
				"actual_yield_pct": actual_yield,
				"yield_variance_pct": flt(actual_yield - expected_yield, 2) if expected_yield else 0.0,
				"loss_pct": flt((loss_kg / raw_in) * 100.0, 2),
				"loss_reason": e.loss_reason or "-",
			}
		)
	return result
