import frappe
from frappe import _, bold
from frappe.utils import flt


def validate_bom(doc, method=None):
	"""Validate oil-cake by-product configuration on extraction BOMs and compute expected yield %."""
	stage = frappe.get_cached_value("Item", doc.item, "ob_processing_stage")
	if stage == "Crude Oil":
		by_products = [
			row
			for row in (doc.get("secondary_items") or [])
			if row.secondary_item_type == "By-Product" and flt(row.qty) > 0
		]
		if not by_products:
			frappe.throw(
				_(
					"Oil Extraction BOM for {0} must define an Oil Cake By-Product row with qty > 0 in Secondary Items."
				).format(bold(doc.item))
			)

	if (doc.get("uom") or frappe.db.get_value("Item", doc.item, "stock_uom")) != "Kg":
		doc.ob_expected_oil_yield_pct = 0.0
		return

	kg_input = sum(
		flt(row.stock_qty or row.qty)
		for row in (doc.get("items") or [])
		if (row.stock_uom or row.uom) == "Kg"
	)
	doc.ob_expected_oil_yield_pct = flt((flt(doc.quantity) / kg_input) * 100.0, 2) if kg_input > 0 else 0.0
