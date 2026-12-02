import frappe
from frappe import _, bold
from frappe.utils import flt

from ob_oils.overrides.notifications import notify_supervisor_excess_loss
from ob_oils.overrides.utils import (
	get_settings,
	latest_batch_qi,
	row_batches,
	validate_not_rejected_qi_batch,
)


def validate_stock_entry(doc, method=None):
	"""Enforce QC controls, oil tank stage/capacity, by-product warehouse, and yield metrics."""
	settings = get_settings()
	if settings.block_rejected_warehouse_release:
		_validate_rejected_material_controls(doc)
	if settings.enforce_tank_capacity:
		_validate_oil_tank_capacity_and_stage(doc)

	if doc.purpose != "Manufacture":
		return

	_validate_by_product_warehouse(doc)
	if settings.enforce_qc_before_packing:
		_validate_filtered_oil_qc_before_packing(doc)

	_compute_manufacture_yield_and_loss(doc, settings)


def on_submit_stock_entry(doc, method=None):
	if doc.purpose != "Manufacture":
		return
	_propagate_source_batches(doc)
	settings = get_settings()
	if not settings.notify_supervisor_on_excess_loss:
		return
	limit = flt(settings.max_process_loss_percentage)
	loss_pct = flt(doc.get("ob_actual_loss_pct"))
	if limit > 0 and loss_pct > limit:
		notify_supervisor_excess_loss(doc, loss_pct=loss_pct, limit_pct=limit, settings=settings)


def _has_accepted_qi(row, doc_name: str | None = None) -> bool:
	if row.get("quality_inspection"):
		return (
			frappe.db.get_value(
				"Quality Inspection",
				{"name": row.quality_inspection, "docstatus": 1, "status": "Accepted"},
				"name",
			)
			is not None
		)

	batches = row_batches(row)
	if batches:
		for batch_no in batches:
			qi = latest_batch_qi(row.item_code, batch_no)
			if not qi or qi.status != "Accepted":
				return False
		return True

	if doc_name and frappe.db.exists(
		"Quality Inspection",
		{"item_code": row.item_code, "reference_name": doc_name, "docstatus": 1, "status": "Accepted"},
	):
		return True

	latest_item_qi = frappe.get_all(
		"Quality Inspection",
		filters={"item_code": row.item_code, "docstatus": 1},
		fields=["status"],
		order_by="creation desc",
		limit=1,
	)
	return bool(latest_item_qi and latest_item_qi[0].status == "Accepted")


def _validate_rejected_material_controls(doc):
	if doc.purpose == "Material Issue":
		return
	for row in doc.get("items") or []:
		if not row.s_warehouse:
			continue
		if frappe.get_cached_value("Warehouse", row.s_warehouse, "is_rejected_warehouse"):
			if not _has_accepted_qi(row, doc.name):
				frappe.throw(
					_(
						"Row #{0}: Cannot release {1} from Rejected Warehouse {2} until an Accepted Quality Inspection is recorded."
					).format(row.idx, bold(row.item_code), bold(row.s_warehouse))
				)
		else:
			validate_not_rejected_qi_batch(row, _("transferred or consumed"))


def _validate_oil_tank_capacity_and_stage(doc):
	incoming_by_tank: dict[str, float] = {}
	for row in doc.get("items") or []:
		if not row.t_warehouse or row.t_warehouse == row.s_warehouse:
			continue
		if not frappe.get_cached_value("Warehouse", row.t_warehouse, "ob_is_oil_tank"):
			continue

		tank_stage = frappe.get_cached_value("Warehouse", row.t_warehouse, "ob_tank_oil_stage")
		item_stage = frappe.get_cached_value("Item", row.item_code, "ob_processing_stage")
		if tank_stage and item_stage and tank_stage != item_stage:
			frappe.throw(
				_(
					"Row #{0}: Tank {1} is designated for {2}, cannot store {3} ({4})."
				).format(row.idx, bold(row.t_warehouse), bold(tank_stage), bold(row.item_code), bold(item_stage))
			)

		capacity = flt(frappe.get_cached_value("Warehouse", row.t_warehouse, "ob_tank_capacity_kg"))
		if capacity <= 0:
			continue
		incoming_by_tank[row.t_warehouse] = incoming_by_tank.get(row.t_warehouse, 0.0) + flt(
			row.transfer_qty or row.qty
		)

	for tank, incoming in incoming_by_tank.items():
		capacity = flt(frappe.get_cached_value("Warehouse", tank, "ob_tank_capacity_kg"))
		current_qty = sum(
			flt(qty) for qty in frappe.get_all("Bin", filters={"warehouse": tank}, pluck="actual_qty")
		)
		projected = flt(current_qty + incoming, 3)
		if projected > capacity:
			frappe.throw(
				_(
					"Tank {0} capacity ({1} Kg) would be exceeded (current {2} Kg + incoming {3} Kg = {4} Kg)."
				).format(bold(tank), bold(capacity), bold(current_qty), bold(incoming), bold(projected))
			)


def _validate_by_product_warehouse(doc):
	for row in doc.get("items") or []:
		if not row.t_warehouse or row.is_finished_item:
			continue
		stage = frappe.get_cached_value("Item", row.item_code, "ob_processing_stage")
		if row.get("secondary_item_type") != "By-Product" and stage != "Oil Cake (By-Product)":
			continue
		wh_name = frappe.get_cached_value("Warehouse", row.t_warehouse, "warehouse_name") or row.t_warehouse
		if frappe.get_cached_value("Warehouse", row.t_warehouse, "is_rejected_warehouse") or wh_name == "Scrap":
			frappe.throw(
				_(
					"Row #{0}: Oil Cake by-product {1} must be stored in a By-product warehouse, not {2}."
				).format(row.idx, bold(row.item_code), bold(row.t_warehouse))
			)


def _validate_filtered_oil_qc_before_packing(doc):
	finished_rows = [row for row in (doc.get("items") or []) if row.is_finished_item]
	if not finished_rows:
		return
	is_packing = any(
		frappe.get_cached_value("Item", row.item_code, "ob_processing_stage") == "Packed Finished Oil"
		for row in finished_rows
	)
	if not is_packing:
		return

	for row in doc.get("items") or []:
		if not row.s_warehouse or row.t_warehouse:
			continue
		stage = frappe.get_cached_value("Item", row.item_code, "ob_processing_stage")
		if stage == "Filtered Oil" and not _has_accepted_qi(row, doc.name):
			frappe.throw(
				_(
					"Row #{0}: Filtered Oil {1} requires an Accepted Quality Inspection before filling and packing."
				).format(row.idx, bold(row.item_code))
			)


def _compute_manufacture_yield_and_loss(doc, settings):
	raw_in_kg = 0.0
	fg_oil_kg = 0.0
	cake_kg = 0.0
	for row in doc.get("items") or []:
		qty_val = flt(row.transfer_qty or row.qty)
		uom = row.stock_uom or row.uom
		if row.s_warehouse and not row.t_warehouse and uom == "Kg":
			raw_in_kg += qty_val
		elif row.is_finished_item and uom == "Kg":
			fg_oil_kg += qty_val
		elif row.t_warehouse and not row.is_finished_item:
			stage = frappe.get_cached_value("Item", row.item_code, "ob_processing_stage")
			if row.get("secondary_item_type") == "By-Product" or stage == "Oil Cake (By-Product)":
				cake_kg += qty_val

	doc.ob_oil_cake_qty = flt(cake_kg, 3)
	doc.ob_oil_yield_pct = flt((fg_oil_kg / raw_in_kg) * 100.0, 2) if raw_in_kg > 0 and fg_oil_kg > 0 else 0.0

	if flt(doc.process_loss_qty) > 0 and not doc.get("ob_loss_reason"):
		frappe.throw(_("Loss / Wastage Reason is required when Process Loss Qty is recorded."))

	if raw_in_kg > 0 and fg_oil_kg > 0 and cake_kg > 0:
		mass_loss_kg = max(0.0, flt(raw_in_kg - fg_oil_kg - cake_kg, 3))
		loss_kg = max(flt(doc.process_loss_qty), mass_loss_kg)
		loss_pct = flt((loss_kg / raw_in_kg) * 100.0, 2)
	elif flt(doc.process_loss_percentage) > 0:
		loss_pct = flt(doc.process_loss_percentage, 2)
	elif flt(doc.fg_completed_qty) > 0 and flt(doc.process_loss_qty) > 0:
		loss_pct = flt((flt(doc.process_loss_qty) / flt(doc.fg_completed_qty)) * 100.0, 2)
	else:
		loss_pct = 0.0

	doc.ob_actual_loss_pct = loss_pct

	limit = flt(settings.max_process_loss_percentage)
	if limit > 0 and loss_pct > limit:
		frappe.msgprint(
			_("Process loss ({0}%) exceeds approved limit ({1}%). Supervisor will be notified.").format(
				bold(loss_pct), bold(limit)
			),
			title=_("Excess Wastage Warning"),
			indicator="orange",
			alert=True,
		)


def _propagate_source_batches(doc):
	"""Link newly manufactured/by-product batches back to the consumed oil/seed batch."""
	source_batches = []
	for row in doc.get("items") or []:
		if not row.s_warehouse or row.t_warehouse:
			continue
		stage = frappe.get_cached_value("Item", row.item_code, "ob_processing_stage")
		if stage == "Packing Material":
			continue
		source_batches.extend(row_batches(row))
	if not source_batches:
		return

	primary_source = source_batches[0]
	for row in doc.get("items") or []:
		if not row.t_warehouse or row.s_warehouse:
			continue
		for target_batch in row_batches(row):
			if target_batch != primary_source and not frappe.db.get_value("Batch", target_batch, "ob_source_batch_no"):
				frappe.db.set_value("Batch", target_batch, "ob_source_batch_no", primary_source)
