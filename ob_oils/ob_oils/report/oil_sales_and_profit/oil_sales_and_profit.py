import frappe
from frappe import _
from frappe.utils import flt


def execute(filters=None):
	filters = frappe._dict(filters or {})
	data = get_data(filters)
	return get_columns(), data, None, get_chart(data)


def get_columns():
	return [
		{"label": _("Item Code"), "fieldname": "item_code", "fieldtype": "Link", "options": "Item", "width": 165},
		{"label": _("Item Name"), "fieldname": "item_name", "fieldtype": "Data", "width": 175},
		{"label": _("Processing Stage"), "fieldname": "processing_stage", "fieldtype": "Data", "width": 140},
		{"label": _("Sold Qty"), "fieldname": "sold_qty", "fieldtype": "Float", "width": 100},
		{"label": _("UOM"), "fieldname": "stock_uom", "fieldtype": "Link", "options": "UOM", "width": 70},
		{"label": _("Litres Sold"), "fieldname": "total_litres", "fieldtype": "Float", "width": 105},
		{"label": _("Sales Revenue"), "fieldname": "revenue", "fieldtype": "Currency", "width": 130},
		{"label": _("Cost of Goods"), "fieldname": "cogs", "fieldtype": "Currency", "width": 130},
		{"label": _("Gross Profit"), "fieldname": "gross_profit", "fieldtype": "Currency", "width": 130},
		{"label": _("Profit Margin %"), "fieldname": "margin_pct", "fieldtype": "Percent", "width": 120},
	]


def _get_item_cost_map(item_codes: list[str], company: str | None) -> dict[str, float]:
	if not item_codes:
		return {}
	sle_rows = frappe.db.sql(
		"""
		SELECT item_code, ABS(SUM(stock_value_difference)) / NULLIF(ABS(SUM(actual_qty)), 0) AS avg_cost
		FROM `tabStock Ledger Entry`
		WHERE is_cancelled = 0 AND actual_qty < 0 AND item_code IN %(items)s
		GROUP BY item_code
		""",
		{"items": item_codes},
		as_dict=True,
	)
	costs = {r.item_code: flt(r.avg_cost) for r in sle_rows if flt(r.avg_cost) > 0}
	for code in item_codes:
		if code not in costs:
			costs[code] = flt(frappe.db.get_value("Item", code, "valuation_rate"))
	return costs


def get_data(filters):
	si_conds = ["si.docstatus = 1", "si.is_return = 0"]
	values = {}
	if filters.get("company"):
		si_conds.append("si.company = %(company)s")
		values["company"] = filters.company
	if filters.get("from_date"):
		si_conds.append("si.posting_date >= %(from_date)s")
		values["from_date"] = filters.from_date
	if filters.get("to_date"):
		si_conds.append("si.posting_date <= %(to_date)s")
		values["to_date"] = filters.to_date

	si_rows = frappe.db.sql(
		f"""
		SELECT
			sii.item_code, it.item_name, it.ob_processing_stage AS processing_stage,
			it.stock_uom, COALESCE(it.ob_pack_size_litres, 0) AS pack_litres,
			COALESCE(it.ob_oil_density_kg_per_l, 0) AS density,
			SUM(sii.stock_qty) AS sold_qty, SUM(sii.base_net_amount) AS revenue
		FROM `tabSales Invoice Item` sii
		INNER JOIN `tabSales Invoice` si ON si.name = sii.parent
		INNER JOIN `tabItem` it ON it.name = sii.item_code
		WHERE {" AND ".join(si_conds)}
		GROUP BY sii.item_code, it.item_name, it.ob_processing_stage, it.stock_uom, it.ob_pack_size_litres, it.ob_oil_density_kg_per_l
		""",
		values,
		as_dict=True,
	)

	# Include unbilled Delivery Notes for by-product / direct dispatches
	dn_conds = ["dn.docstatus = 1", "dn.is_return = 0", "COALESCE(dni.billed_amt, 0) = 0"]
	if filters.get("company"):
		dn_conds.append("dn.company = %(company)s")
	if filters.get("from_date"):
		dn_conds.append("dn.posting_date >= %(from_date)s")
	if filters.get("to_date"):
		dn_conds.append("dn.posting_date <= %(to_date)s")

	dn_rows = frappe.db.sql(
		f"""
		SELECT
			dni.item_code, it.item_name, it.ob_processing_stage AS processing_stage,
			it.stock_uom, COALESCE(it.ob_pack_size_litres, 0) AS pack_litres,
			COALESCE(it.ob_oil_density_kg_per_l, 0) AS density,
			SUM(dni.stock_qty) AS sold_qty, SUM(dni.base_net_amount) AS revenue
		FROM `tabDelivery Note Item` dni
		INNER JOIN `tabDelivery Note` dn ON dn.name = dni.parent
		INNER JOIN `tabItem` it ON it.name = dni.item_code
		WHERE {" AND ".join(dn_conds)}
		GROUP BY dni.item_code, it.item_name, it.ob_processing_stage, it.stock_uom, it.ob_pack_size_litres, it.ob_oil_density_kg_per_l
		""",
		values,
		as_dict=True,
	)

	merged: dict[str, dict] = {}
	for row in si_rows + dn_rows:
		entry = merged.setdefault(
			row.item_code,
			{
				"item_code": row.item_code,
				"item_name": row.item_name,
				"processing_stage": row.processing_stage or "-",
				"stock_uom": row.stock_uom,
				"pack_litres": flt(row.pack_litres),
				"density": flt(row.density),
				"sold_qty": 0.0,
				"revenue": 0.0,
			},
		)
		entry["sold_qty"] += flt(row.sold_qty)
		entry["revenue"] += flt(row.revenue)

	cost_map = _get_item_cost_map(list(merged.keys()), filters.get("company"))
	result = []
	for item_code, row in sorted(merged.items(), key=lambda x: -x[1]["revenue"]):
		qty = flt(row["sold_qty"], 3)
		rev = flt(row["revenue"], 2)
		cogs = flt(qty * cost_map.get(item_code, 0.0), 2)
		profit = flt(rev - cogs, 2)
		litres = (
			flt(qty * row["pack_litres"], 3)
			if row["pack_litres"] > 0
			else (flt(qty / row["density"], 3) if row["stock_uom"] == "Kg" and row["density"] > 0 else 0.0)
		)
		result.append(
			{
				"item_code": item_code,
				"item_name": row["item_name"],
				"processing_stage": row["processing_stage"],
				"sold_qty": qty,
				"stock_uom": row["stock_uom"],
				"total_litres": litres,
				"revenue": rev,
				"cogs": cogs,
				"gross_profit": profit,
				"margin_pct": flt((profit / rev) * 100.0, 2) if rev > 0 else 0.0,
			}
		)
	return result


def get_chart(data):
	if not data:
		return None
	return {
		"data": {
			"labels": [r["item_name"] for r in data],
			"datasets": [
				{"name": _("Revenue"), "values": [flt(r["revenue"]) for r in data]},
				{"name": _("Gross Profit"), "values": [flt(r["gross_profit"]) for r in data]},
			],
		},
		"type": "bar",
		"colors": ["#D97706", "#16A34A"],
	}
