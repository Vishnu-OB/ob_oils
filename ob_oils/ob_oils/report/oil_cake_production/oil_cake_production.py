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
		{"label": _("Produced Qty (Kg)"), "fieldname": "produced_qty", "fieldtype": "Float", "width": 135},
		{"label": _("Production Value"), "fieldname": "produced_value", "fieldtype": "Currency", "width": 135},
		{"label": _("Current Stock (Kg)"), "fieldname": "stock_qty", "fieldtype": "Float", "width": 135},
		{"label": _("Stock Value"), "fieldname": "stock_value", "fieldtype": "Currency", "width": 125},
		{"label": _("Sold Qty (Kg)"), "fieldname": "sold_qty", "fieldtype": "Float", "width": 120},
		{"label": _("Sales Revenue"), "fieldname": "sold_amount", "fieldtype": "Currency", "width": 130},
	]


def get_data(filters):
	items = frappe.get_all(
		"Item",
		filters={"ob_processing_stage": "Oil Cake (By-Product)"},
		fields=["name", "item_name"],
		order_by="name asc",
	)
	if not items:
		return []

	values = {"items": [i.name for i in items]}
	date_cond = ""
	if filters.get("from_date"):
		date_cond += " AND se.posting_date >= %(from_date)s"
		values["from_date"] = filters.from_date
	if filters.get("to_date"):
		date_cond += " AND se.posting_date <= %(to_date)s"
		values["to_date"] = filters.to_date
	if filters.get("company"):
		date_cond += " AND se.company = %(company)s"
		values["company"] = filters.company

	prod_map = {
		r.item_code: r
		for r in frappe.db.sql(
			f"""
			SELECT sed.item_code, SUM(sed.transfer_qty) AS qty, SUM(sed.amount) AS amount
			FROM `tabStock Entry Detail` sed
			INNER JOIN `tabStock Entry` se ON se.name = sed.parent
			WHERE se.docstatus = 1 AND se.purpose = 'Manufacture'
			  AND sed.t_warehouse IS NOT NULL AND sed.item_code IN %(items)s {date_cond}
			GROUP BY sed.item_code
			""",
			values,
			as_dict=True,
		)
	}
	bin_map = {
		r.item_code: r
		for r in frappe.db.sql(
			"""
			SELECT item_code, SUM(actual_qty) AS qty, SUM(stock_value) AS value
			FROM `tabBin`
			WHERE item_code IN %(items)s
			GROUP BY item_code
			""",
			{"items": values["items"]},
			as_dict=True,
		)
	}
	dn_map = {
		r.item_code: r
		for r in frappe.db.sql(
			"""
			SELECT dni.item_code, SUM(dni.stock_qty) AS qty, SUM(dni.amount) AS amount
			FROM `tabDelivery Note Item` dni
			INNER JOIN `tabDelivery Note` dn ON dn.name = dni.parent
			WHERE dn.docstatus = 1 AND dn.is_return = 0 AND dni.item_code IN %(items)s
			GROUP BY dni.item_code
			""",
			{"items": values["items"]},
			as_dict=True,
		)
	}

	rows = []
	for item in items:
		p = prod_map.get(item.name, {})
		b = bin_map.get(item.name, {})
		s = dn_map.get(item.name, {})
		rows.append(
			{
				"item_code": item.name,
				"item_name": item.item_name,
				"produced_qty": flt(p.get("qty"), 3),
				"produced_value": flt(p.get("amount"), 2),
				"stock_qty": flt(b.get("qty"), 3),
				"stock_value": flt(b.get("value"), 2),
				"sold_qty": flt(s.get("qty"), 3),
				"sold_amount": flt(s.get("amount"), 2),
			}
		)
	return rows
