import frappe
from frappe import _
from frappe.utils import flt


def execute(filters=None):
	filters = frappe._dict(filters or {})
	return get_columns(), get_data(filters)


def get_columns():
	return [
		{"label": _("Batch"), "fieldname": "batch_id", "fieldtype": "Link", "options": "Batch", "width": 120},
		{"label": _("Item Code"), "fieldname": "item", "fieldtype": "Link", "options": "Item", "width": 150},
		{"label": _("Processing Stage"), "fieldname": "processing_stage", "fieldtype": "Data", "width": 135},
		{"label": _("Source Batch"), "fieldname": "ob_source_batch_no", "fieldtype": "Link", "options": "Batch", "width": 120},
		{"label": _("Root Raw Batch"), "fieldname": "root_raw_batch", "fieldtype": "Link", "options": "Batch", "width": 120},
		{"label": _("Traceability Chain"), "fieldname": "trace_chain", "fieldtype": "Data", "width": 250},
		{"label": _("Supplier"), "fieldname": "supplier", "fieldtype": "Link", "options": "Supplier", "width": 150},
		{"label": _("Supplier Batch Ref"), "fieldname": "ob_supplier_batch_no", "fieldtype": "Data", "width": 125},
		{"label": _("Quality Inspection"), "fieldname": "quality_inspection", "fieldtype": "Link", "options": "Quality Inspection", "width": 145},
		{"label": _("QI Status"), "fieldname": "qi_status", "fieldtype": "Data", "width": 95},
		{"label": _("Batch Qty"), "fieldname": "batch_qty", "fieldtype": "Float", "width": 95},
		{"label": _("UOM"), "fieldname": "stock_uom", "fieldtype": "Link", "options": "UOM", "width": 70},
		{"label": _("Sold Qty"), "fieldname": "sold_qty", "fieldtype": "Float", "width": 90},
		{"label": _("Customers"), "fieldname": "customers", "fieldtype": "Data", "width": 180},
		{"label": _("Delivery Notes"), "fieldname": "delivery_notes", "fieldtype": "Data", "width": 170},
		{"label": _("Mfg Date"), "fieldname": "manufacturing_date", "fieldtype": "Date", "width": 95},
		{"label": _("Expiry Date"), "fieldname": "expiry_date", "fieldtype": "Date", "width": 95},
	]


def _trace_chain(batch_id: str, parent_map: dict[str, dict]) -> tuple[str, str]:
	chain = [batch_id]
	seen = {batch_id}
	cur = parent_map.get(batch_id, {}).get("ob_source_batch_no")
	while cur and cur not in seen:
		chain.append(cur)
		seen.add(cur)
		cur = parent_map.get(cur, {}).get("ob_source_batch_no")
	chain.reverse()
	return chain[0], " → ".join(chain)


def _batch_sales_map(batch_ids: list[str]) -> dict[str, dict]:
	if not batch_ids:
		return {}
	direct_rows = frappe.db.sql(
		"""
		SELECT dni.batch_no, dn.name AS dn_name, dn.customer, dni.stock_qty AS qty
		FROM `tabDelivery Note Item` dni
		INNER JOIN `tabDelivery Note` dn ON dn.name = dni.parent
		WHERE dn.docstatus = 1 AND dn.is_return = 0 AND dni.batch_no IN %(batches)s
		""",
		{"batches": batch_ids},
		as_dict=True,
	)
	bundle_rows = frappe.db.sql(
		"""
		SELECT sbe.batch_no, dn.name AS dn_name, dn.customer, ABS(sbe.qty) AS qty
		FROM `tabSerial and Batch Entry` sbe
		INNER JOIN `tabSerial and Batch Bundle` sbb ON sbb.name = sbe.parent
		INNER JOIN `tabDelivery Note` dn ON dn.name = sbb.voucher_no
		WHERE dn.docstatus = 1 AND dn.is_return = 0
		  AND sbb.voucher_type = 'Delivery Note'
		  AND sbe.batch_no IN %(batches)s
		""",
		{"batches": batch_ids},
		as_dict=True,
	)

	sales: dict[str, dict] = {}
	seen_dn_batch: set[tuple[str, str]] = set()
	for row in direct_rows + bundle_rows:
		key = (row.dn_name, row.batch_no)
		if key in seen_dn_batch:
			continue
		seen_dn_batch.add(key)
		entry = sales.setdefault(row.batch_no, {"qty": 0.0, "customers": set(), "dns": set()})
		entry["qty"] += flt(row.qty)
		if row.customer:
			entry["customers"].add(row.customer)
		entry["dns"].add(row.dn_name)
	return sales


def get_data(filters):
	all_batches = frappe.db.sql(
		"""
		SELECT
			b.name AS batch_id, b.item, it.ob_processing_stage AS processing_stage,
			b.ob_source_batch_no, b.supplier, b.ob_supplier_batch_no,
			b.manufacturing_date, b.expiry_date, b.batch_qty, b.stock_uom
		FROM `tabBatch` b
		INNER JOIN `tabItem` it ON it.name = b.item
		WHERE b.disabled = 0
		ORDER BY b.creation DESC
		""",
		as_dict=True,
	)
	if not all_batches:
		return []

	parent_map = {b.batch_id: b for b in all_batches}
	batch_ids = list(parent_map.keys())
	qi_rows = frappe.db.sql(
		"""
		SELECT batch_no, name, status
		FROM `tabQuality Inspection`
		WHERE docstatus = 1 AND batch_no IN %(batches)s
		ORDER BY creation DESC
		""",
		{"batches": batch_ids},
		as_dict=True,
	)
	qi_map = {}
	for q in qi_rows:
		qi_map.setdefault(q.batch_no, q)

	sales_map = _batch_sales_map(batch_ids)
	result = []
	for row in all_batches:
		root_batch, chain_str = _trace_chain(row.batch_id, parent_map)
		if filters.get("item") and row.item != filters.item:
			continue
		if filters.get("batch_id") and filters.batch_id not in (row.batch_id, row.ob_source_batch_no, root_batch):
			continue

		root_info = parent_map.get(root_batch, {})
		qi = qi_map.get(row.batch_id)
		sale = sales_map.get(row.batch_id, {})
		result.append(
			{
				**row,
				"batch_qty": flt(row.batch_qty, 3),
				"root_raw_batch": root_batch if root_batch != row.batch_id else "",
				"trace_chain": chain_str,
				"supplier": row.supplier or root_info.get("supplier"),
				"ob_supplier_batch_no": row.ob_supplier_batch_no or root_info.get("ob_supplier_batch_no"),
				"quality_inspection": qi.name if qi else "",
				"qi_status": qi.status if qi else "Pending",
				"sold_qty": flt(sale.get("qty", 0.0), 3),
				"customers": ", ".join(sorted(sale.get("customers", ()))),
				"delivery_notes": ", ".join(sorted(sale.get("dns", ()))),
			}
		)
	return result
