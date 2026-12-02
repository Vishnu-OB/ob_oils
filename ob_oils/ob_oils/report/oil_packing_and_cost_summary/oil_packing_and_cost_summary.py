import frappe
from frappe import _
from frappe.utils import flt


def execute(filters=None):
	filters = frappe._dict(filters or {})
	return get_columns(), get_data(filters)


def get_columns():
	return [
		{"label": _("Item Code"), "fieldname": "item_code", "fieldtype": "Link", "options": "Item", "width": 160},
		{"label": _("Item Name"), "fieldname": "item_name", "fieldtype": "Data", "width": 180},
		{"label": _("Pack Size (L)"), "fieldname": "pack_litres", "fieldtype": "Float", "width": 105},
		{"label": _("Density (Kg/L)"), "fieldname": "density", "fieldtype": "Float", "width": 110},
		{"label": _("Packed Units (Nos)"), "fieldname": "packed_units", "fieldtype": "Float", "width": 130},
		{"label": _("Total Litres"), "fieldname": "total_litres", "fieldtype": "Float", "width": 115},
		{"label": _("Total Oil Weight (Kg)"), "fieldname": "total_kg", "fieldtype": "Float", "width": 140},
		{"label": _("Total Production Cost"), "fieldname": "total_cost", "fieldtype": "Currency", "width": 145},
		{"label": _("Cost / Unit"), "fieldname": "cost_per_unit", "fieldtype": "Currency", "width": 110},
		{"label": _("Cost / Litre"), "fieldname": "cost_per_litre", "fieldtype": "Currency", "width": 110},
		{"label": _("Cost / Kg"), "fieldname": "cost_per_kg", "fieldtype": "Currency", "width": 105},
	]


def get_data(filters):
	conditions = [
		"se.docstatus = 1",
		"se.purpose = 'Manufacture'",
		"sed.is_finished_item = 1",
		"it.ob_processing_stage = 'Packed Finished Oil'",
	]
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
			sed.item_code, it.item_name,
			COALESCE(it.ob_pack_size_litres, 0) AS pack_litres,
			COALESCE(it.ob_oil_density_kg_per_l, 0) AS density,
			COALESCE(it.ob_net_oil_weight_kg, 0) AS net_kg_per_unit,
			SUM(sed.transfer_qty) AS packed_units,
			SUM(sed.amount) AS total_cost
		FROM `tabStock Entry Detail` sed
		INNER JOIN `tabStock Entry` se ON se.name = sed.parent
		INNER JOIN `tabItem` it ON it.name = sed.item_code
		WHERE {" AND ".join(conditions)}
		GROUP BY sed.item_code, it.item_name, it.ob_pack_size_litres, it.ob_oil_density_kg_per_l, it.ob_net_oil_weight_kg
		ORDER BY it.ob_pack_size_litres ASC, sed.item_code ASC
		""",
		values,
		as_dict=True,
	)
	for row in rows:
		units = flt(row.packed_units)
		cost = flt(row.total_cost)
		total_l = flt(units * flt(row.pack_litres), 3)
		total_kg = flt(units * flt(row.net_kg_per_unit), 3)
		row.total_litres = total_l
		row.total_kg = total_kg
		row.cost_per_unit = flt(cost / units, 2) if units > 0 else 0.0
		row.cost_per_litre = flt(cost / total_l, 2) if total_l > 0 else 0.0
		row.cost_per_kg = flt(cost / total_kg, 2) if total_kg > 0 else 0.0
	return rows
