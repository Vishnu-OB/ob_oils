import frappe
from frappe import _
from frappe.utils import flt


def execute(filters=None):
	filters = frappe._dict(filters or {})
	return get_columns(), get_data(filters)


def get_columns():
	return [
		{"label": _("Item Code"), "fieldname": "item_code", "fieldtype": "Link", "options": "Item", "width": 165},
		{"label": _("Item Name"), "fieldname": "item_name", "fieldtype": "Data", "width": 175},
		{"label": _("Processing Stage"), "fieldname": "processing_stage", "fieldtype": "Data", "width": 140},
		{"label": _("Produced Qty"), "fieldname": "produced_qty", "fieldtype": "Float", "width": 115},
		{"label": _("UOM"), "fieldname": "stock_uom", "fieldtype": "Link", "options": "UOM", "width": 70},
		{"label": _("Net Weight (Kg)"), "fieldname": "total_kg", "fieldtype": "Float", "width": 125},
		{"label": _("Volume (Litres)"), "fieldname": "total_litres", "fieldtype": "Float", "width": 120},
		{"label": _("Total Cost"), "fieldname": "total_cost", "fieldtype": "Currency", "width": 130},
		{"label": _("Cost / Unit"), "fieldname": "cost_per_unit", "fieldtype": "Currency", "width": 105},
		{"label": _("Cost / Kg"), "fieldname": "cost_per_kg", "fieldtype": "Currency", "width": 105},
		{"label": _("Cost / Litre"), "fieldname": "cost_per_litre", "fieldtype": "Currency", "width": 110},
	]


def get_data(filters):
	conditions = ["se.docstatus = 1", "se.purpose = 'Manufacture'", "sed.is_finished_item = 1"]
	values = {}
	if filters.get("company"):
		conditions.append("se.company = %(company)s")
		values["company"] = filters.company
	if filters.get("from_date"):
		conditions.append("se.posting_date >= %(from_date)s")
		values["from_date"] = filters.from_date
	if filters.get("to_date"):
		conditions.append("se.posting_date <= %(to_date)s")
		values["to_date"] = filters.to_date

	rows = frappe.db.sql(
		f"""
		SELECT
			sed.item_code, it.item_name, it.ob_processing_stage AS processing_stage,
			sed.stock_uom, COALESCE(it.ob_oil_density_kg_per_l, 0) AS density,
			COALESCE(it.ob_pack_size_litres, 0) AS pack_litres,
			COALESCE(it.ob_net_oil_weight_kg, 0) AS net_kg_per_unit,
			SUM(sed.transfer_qty) AS produced_qty, SUM(sed.amount) AS total_cost
		FROM `tabStock Entry Detail` sed
		INNER JOIN `tabStock Entry` se ON se.name = sed.parent
		INNER JOIN `tabItem` it ON it.name = sed.item_code
		WHERE {" AND ".join(conditions)}
		GROUP BY sed.item_code, it.item_name, it.ob_processing_stage, sed.stock_uom, it.ob_oil_density_kg_per_l, it.ob_pack_size_litres, it.ob_net_oil_weight_kg
		ORDER BY it.ob_processing_stage ASC, sed.item_code ASC
		""",
		values,
		as_dict=True,
	)
	for row in rows:
		qty = flt(row.produced_qty)
		cost = flt(row.total_cost)
		if row.stock_uom == "Kg":
			total_kg = qty
			total_litres = flt(qty / flt(row.density), 3) if flt(row.density) > 0 else 0.0
		else:
			total_litres = flt(qty * flt(row.pack_litres), 3)
			total_kg = flt(qty * flt(row.net_kg_per_unit), 3)

		row.produced_qty = flt(qty, 3)
		row.total_kg = flt(total_kg, 3)
		row.total_litres = total_litres
		row.total_cost = flt(cost, 2)
		row.cost_per_unit = flt(cost / qty, 2) if qty > 0 else 0.0
		row.cost_per_kg = flt(cost / total_kg, 2) if total_kg > 0 else 0.0
		row.cost_per_litre = flt(cost / total_litres, 2) if total_litres > 0 else 0.0
	return rows
