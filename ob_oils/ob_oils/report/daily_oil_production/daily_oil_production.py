import frappe
from frappe import _
from frappe.utils import flt


def execute(filters=None):
	filters = frappe._dict(filters or {})
	data = get_data(filters)
	return get_columns(), data, None, get_chart(data)


def get_columns():
	return [
		{"label": _("Posting Date"), "fieldname": "posting_date", "fieldtype": "Date", "width": 105},
		{"label": _("Work Order"), "fieldname": "work_order", "fieldtype": "Link", "options": "Work Order", "width": 140},
		{"label": _("Stock Entry"), "fieldname": "stock_entry", "fieldtype": "Link", "options": "Stock Entry", "width": 140},
		{"label": _("Stage"), "fieldname": "processing_stage", "fieldtype": "Data", "width": 135},
		{"label": _("Item Code"), "fieldname": "item_code", "fieldtype": "Link", "options": "Item", "width": 150},
		{"label": _("Item Name"), "fieldname": "item_name", "fieldtype": "Data", "width": 170},
		{"label": _("Produced Qty"), "fieldname": "produced_qty", "fieldtype": "Float", "width": 115},
		{"label": _("UOM"), "fieldname": "stock_uom", "fieldtype": "Link", "options": "UOM", "width": 80},
		{"label": _("Oil Cake Qty (Kg)"), "fieldname": "oil_cake_qty", "fieldtype": "Float", "width": 125},
		{"label": _("Target Warehouse"), "fieldname": "t_warehouse", "fieldtype": "Link", "options": "Warehouse", "width": 165},
		{"label": _("Production Value"), "fieldname": "amount", "fieldtype": "Currency", "width": 130},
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
			se.posting_date, se.work_order, se.name AS stock_entry,
			it.ob_processing_stage AS processing_stage,
			sed.item_code, it.item_name, sed.transfer_qty AS produced_qty,
			sed.stock_uom, se.ob_oil_cake_qty AS oil_cake_qty,
			sed.t_warehouse, sed.amount
		FROM `tabStock Entry` se
		INNER JOIN `tabStock Entry Detail` sed ON sed.parent = se.name
		INNER JOIN `tabItem` it ON it.name = sed.item_code
		WHERE {" AND ".join(conditions)}
		ORDER BY se.posting_date DESC, se.creation DESC
		""",
		values,
		as_dict=True,
	)
	for row in rows:
		row.produced_qty = flt(row.produced_qty, 3)
		row.oil_cake_qty = flt(row.oil_cake_qty, 3)
	return rows


def get_chart(data):
	by_stage: dict[str, float] = {}
	for row in data:
		stage = row.get("processing_stage") or "Other"
		by_stage[stage] = by_stage.get(stage, 0.0) + flt(row.get("produced_qty"))
	if not by_stage:
		return None
	return {
		"data": {
			"labels": list(by_stage.keys()),
			"datasets": [{"name": _("Produced Qty"), "values": list(by_stage.values())}],
		},
		"type": "bar",
		"colors": ["#D97706"],
	}
