import frappe
from frappe import _, bold
from frappe.utils import flt

from ob_oils.overrides.utils import get_settings, validate_not_rejected_qi_batch


def _ensure_not_rejected_warehouse(warehouse: str, row_idx: int):
	if warehouse and frappe.get_cached_value("Warehouse", warehouse, "is_rejected_warehouse"):
		frappe.throw(
			_("Row #{0}: Warehouse {1} is a Rejected Warehouse and cannot be shipped or sold directly.").format(
				row_idx, bold(warehouse)
			)
		)


def _validate_outward_rows(doc):
	if not get_settings().block_rejected_warehouse_release:
		return
	for row in doc.get("items") or []:
		_ensure_not_rejected_warehouse(row.warehouse, row.idx)
		validate_not_rejected_qi_batch(row, _("sold or delivered"))


def validate_delivery_note(doc, method=None):
	"""Block delivery of stock from Rejected Warehouses or batches with Rejected Quality Inspection."""
	_validate_outward_rows(doc)


def validate_sales_invoice(doc, method=None):
	"""Block direct stock-updating Sales Invoices from Rejected Warehouses or Rejected batches."""
	if doc.get("update_stock"):
		_validate_outward_rows(doc)
