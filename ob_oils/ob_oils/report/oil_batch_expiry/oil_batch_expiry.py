import frappe
from frappe import _
from frappe.utils import date_diff, flt, nowdate


def execute(filters=None):
	filters = frappe._dict(filters or {})
	return get_columns(), get_data(filters)


def get_columns():
	return [
		{"label": _("Batch"), "fieldname": "batch_id", "fieldtype": "Link", "options": "Batch", "width": 125},
		{"label": _("Item Code"), "fieldname": "item", "fieldtype": "Link", "options": "Item", "width": 160},
		{"label": _("Item Name"), "fieldname": "item_name", "fieldtype": "Data", "width": 170},
		{"label": _("Processing Stage"), "fieldname": "processing_stage", "fieldtype": "Data", "width": 140},
		{"label": _("Mfg Date"), "fieldname": "manufacturing_date", "fieldtype": "Date", "width": 100},
		{"label": _("Expiry Date"), "fieldname": "expiry_date", "fieldtype": "Date", "width": 100},
		{"label": _("Days Left"), "fieldname": "days_left", "fieldtype": "Int", "width": 95},
		{"label": _("Batch Qty"), "fieldname": "batch_qty", "fieldtype": "Float", "width": 100},
		{"label": _("UOM"), "fieldname": "stock_uom", "fieldtype": "Link", "options": "UOM", "width": 70},
		{"label": _("Expiry Status"), "fieldname": "expiry_status", "fieldtype": "Data", "width": 130},
	]


def _expiry_status(days_left: int | None) -> str:
	if days_left is None:
		return "No Expiry Date"
	if days_left < 0:
		return "Expired"
	if days_left <= 30:
		return "Near Expiry (<=30d)"
	if days_left <= 90:
		return "Watch (<=90d)"
	return "Safe"


def get_data(filters):
	conditions = ["b.disabled = 0"]
	values = {}
	if filters.get("item"):
		conditions.append("b.item = %(item)s")
		values["item"] = filters.item
	if not filters.get("include_zero_qty"):
		conditions.append("b.batch_qty > 0")

	today = nowdate()
	rows = frappe.db.sql(
		f"""
		SELECT
			b.name AS batch_id, b.item, it.item_name, it.ob_processing_stage AS processing_stage,
			b.manufacturing_date, b.expiry_date, b.batch_qty, b.stock_uom
		FROM `tabBatch` b
		INNER JOIN `tabItem` it ON it.name = b.item
		WHERE {" AND ".join(conditions)}
		ORDER BY b.expiry_date ASC, b.name ASC
		""",
		values,
		as_dict=True,
	)

	max_days = filters.get("within_days")
	result = []
	for row in rows:
		days_left = date_diff(row.expiry_date, today) if row.expiry_date else None
		if max_days is not None and max_days != "" and days_left is not None and days_left > int(max_days):
			continue
		row.batch_qty = flt(row.batch_qty, 3)
		row.days_left = days_left
		row.expiry_status = _expiry_status(days_left)
		result.append(row)
	return result
