import frappe
from frappe import _, bold


def get_settings():
	"""Return cached OB Oils Settings or safe defaults before migration completes."""
	if not frappe.db.exists("DocType", "OB Oils Settings"):
		return frappe._dict(
			default_oil_density_kg_per_litre=0.915,
			max_process_loss_percentage=3.0,
			min_expected_oil_yield_percentage=35.0,
			block_rejected_warehouse_release=1,
			enforce_tank_capacity=1,
			enforce_qc_before_packing=1,
			notify_supervisor_on_excess_loss=1,
			supervisor_role="Manufacturing Manager",
		)
	return frappe.get_cached_doc("OB Oils Settings")


def row_batches(row) -> list[str]:
	"""Extract batch numbers from direct batch_no or Serial and Batch Bundle."""
	if row.get("batch_no"):
		return [row.batch_no]
	if row.get("serial_and_batch_bundle"):
		return frappe.get_all(
			"Serial and Batch Entry",
			filters={"parent": row.serial_and_batch_bundle, "batch_no": ("is", "set")},
			pluck="batch_no",
		)
	return []


def latest_batch_qi(item_code: str, batch_no: str):
	"""Return the latest submitted Quality Inspection for a specific item and batch."""
	rows = frappe.get_all(
		"Quality Inspection",
		filters={"item_code": item_code, "batch_no": batch_no, "docstatus": 1},
		fields=["name", "status"],
		order_by="creation desc",
		limit=1,
	)
	return rows[0] if rows else None


def validate_not_rejected_qi_batch(row, action_label: str):
	"""Block using, transferring, or selling a batch whose latest submitted QI is Rejected."""
	for batch_no in row_batches(row):
		qi = latest_batch_qi(row.item_code, batch_no)
		if qi and qi.status == "Rejected":
			frappe.throw(
				_(
					"Row #{0}: Batch {1} failed Quality Inspection ({2}) and cannot be {3} until a newer Accepted inspection is submitted."
				).format(row.idx, bold(batch_no), bold(qi.name), action_label)
			)


@frappe.whitelist()
def get_tank_stock_number_card(filters=None):
	"""Return total oil stock in Kg across all oil tank warehouses."""
	total = frappe.db.sql(
		"""
		SELECT COALESCE(SUM(b.actual_qty), 0)
		FROM `tabBin` b
		INNER JOIN `tabWarehouse` w ON w.name = b.warehouse
		WHERE w.ob_is_oil_tank = 1
		"""
	)[0][0]
	return {
		"value": frappe.utils.flt(total, 2),
		"fieldtype": "Float",
		"route": ["query-report", "Tank-wise Oil Stock"],
	}

