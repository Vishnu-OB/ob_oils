import frappe
from frappe import _
from frappe.utils import flt

from ob_oils.overrides.utils import get_settings


def _sync_litre_uom_conversion(doc, conversion_factor: float):
	if conversion_factor <= 0 or not frappe.db.exists("UOM", "Litre"):
		return
	existing = next((row for row in (doc.get("uoms") or []) if row.uom == "Litre"), None)
	if existing:
		existing.conversion_factor = conversion_factor
	else:
		doc.append("uoms", {"uom": "Litre", "conversion_factor": conversion_factor})


def validate_item(doc, method=None):
	"""Compute density-based Net Oil Weight (Kg) and sync Litre UOM conversion factor."""
	pack_litres = flt(doc.get("ob_pack_size_litres"))
	density = flt(doc.get("ob_oil_density_kg_per_l"))
	if pack_litres < 0 or density < 0:
		frappe.throw(_("Pack Volume (Litres) and Oil Density (Kg/Litre) cannot be negative."))

	if pack_litres > 0 and density <= 0:
		density = flt(get_settings().default_oil_density_kg_per_litre) or 0.915
		doc.ob_oil_density_kg_per_l = density

	doc.ob_net_oil_weight_kg = flt(pack_litres * density, 4) if pack_litres > 0 and density > 0 else 0.0

	if doc.stock_uom == "Kg" and density > 0:
		_sync_litre_uom_conversion(doc, flt(density, 6))
	elif doc.stock_uom == "Nos" and pack_litres > 0:
		_sync_litre_uom_conversion(doc, flt(1.0 / pack_litres, 6))
