import frappe
from frappe import _
from frappe.utils import flt
from erpnext.stock.doctype.batch.batch import get_batch_qty


def execute(filters=None):
	filters = frappe._dict(filters or {})
	data = get_data(filters)
	return get_columns(), data, None, get_chart(data)


def get_columns():
	return [
		{"label": _("Tank / Warehouse"), "fieldname": "warehouse", "fieldtype": "Link", "options": "Warehouse", "width": 190},
		{"label": _("Tank Stage"), "fieldname": "tank_stage", "fieldtype": "Data", "width": 110},
		{"label": _("Item Code"), "fieldname": "item_code", "fieldtype": "Link", "options": "Item", "width": 165},
		{"label": _("Item Name"), "fieldname": "item_name", "fieldtype": "Data", "width": 170},
		{"label": _("Batch No"), "fieldname": "batch_no", "fieldtype": "Link", "options": "Batch", "width": 120},
		{"label": _("Current Stock (Kg)"), "fieldname": "actual_qty", "fieldtype": "Float", "width": 130},
		{"label": _("Tank Capacity (Kg)"), "fieldname": "capacity_kg", "fieldtype": "Float", "width": 130},
		{"label": _("Available Space (Kg)"), "fieldname": "available_kg", "fieldtype": "Float", "width": 135},
		{"label": _("Utilization %"), "fieldname": "utilization_pct", "fieldtype": "Percent", "width": 110},
		{"label": _("Stock Value"), "fieldname": "stock_value", "fieldtype": "Currency", "width": 120},
	]


def get_data(filters):
	conditions = ["w.ob_is_oil_tank = 1", "w.disabled = 0"]
	values = {}
	if filters.get("company"):
		conditions.append("w.company = %(company)s")
		values["company"] = filters.company
	if filters.get("warehouse"):
		conditions.append("w.name = %(warehouse)s")
		values["warehouse"] = filters.warehouse

	tanks = frappe.db.sql(
		f"""
		SELECT w.name AS warehouse, w.company, w.ob_tank_capacity_kg AS capacity_kg, w.ob_tank_oil_stage AS tank_stage
		FROM `tabWarehouse` w
		WHERE {" AND ".join(conditions)}
		ORDER BY w.name ASC
		""",
		values,
		as_dict=True,
	)

	rows = []
	for tank in tanks:
		cap = flt(tank.capacity_kg)
		bins = frappe.get_all(
			"Bin",
			filters={"warehouse": tank.warehouse, "actual_qty": ("!=", 0)},
			fields=["item_code", "actual_qty", "stock_value"],
		)
		if not bins:
			rows.append(
				{
					"warehouse": tank.warehouse,
					"tank_stage": tank.tank_stage or "-",
					"item_code": "",
					"item_name": "",
					"batch_no": "",
					"actual_qty": 0.0,
					"capacity_kg": cap,
					"available_kg": cap,
					"utilization_pct": 0.0,
					"stock_value": 0.0,
				}
			)
			continue

		total_tank_qty = sum(flt(b.actual_qty) for b in bins)
		for b in bins:
			item_name = frappe.db.get_value("Item", b.item_code, "item_name")
			val_rate = flt(b.stock_value) / flt(b.actual_qty) if flt(b.actual_qty) else 0.0
			batches = [row for row in (get_batch_qty(item_code=b.item_code, warehouse=tank.warehouse) or []) if flt(row.get("qty")) != 0]
			if batches:
				for batch_row in batches:
					qty = flt(batch_row.get("qty"), 3)
					rows.append(
						{
							"warehouse": tank.warehouse,
							"tank_stage": tank.tank_stage or "-",
							"item_code": b.item_code,
							"item_name": item_name,
							"batch_no": batch_row.get("batch_no"),
							"actual_qty": qty,
							"capacity_kg": cap,
							"available_kg": max(0.0, flt(cap - total_tank_qty, 3)) if cap > 0 else 0.0,
							"utilization_pct": flt((qty / cap) * 100.0, 2) if cap > 0 else 0.0,
							"stock_value": flt(qty * val_rate, 2),
						}
					)
			else:
				qty = flt(b.actual_qty, 3)
				rows.append(
					{
						"warehouse": tank.warehouse,
						"tank_stage": tank.tank_stage or "-",
						"item_code": b.item_code,
						"item_name": item_name,
						"batch_no": "",
						"actual_qty": qty,
						"capacity_kg": cap,
						"available_kg": max(0.0, flt(cap - total_tank_qty, 3)) if cap > 0 else 0.0,
						"utilization_pct": flt((qty / cap) * 100.0, 2) if cap > 0 else 0.0,
						"stock_value": flt(b.stock_value, 2),
					}
				)
	return rows


def get_chart(data):
	by_tank: dict[str, float] = {}
	for row in data:
		by_tank[row["warehouse"]] = by_tank.get(row["warehouse"], 0.0) + flt(row["actual_qty"])
	if not by_tank:
		return None
	return {
		"data": {
			"labels": list(by_tank.keys()),
			"datasets": [{"name": _("Stock (Kg)"), "values": list(by_tank.values())}],
		},
		"type": "bar",
		"colors": ["#B45309"],
	}
