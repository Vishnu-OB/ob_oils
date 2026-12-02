import frappe
from frappe.utils import add_days, flt, nowdate

from ob_oils.setup_masters import COMPANY, setup_all_masters, wh


def _ensure_batch(batch_id: str, item_code: str, source_batch: str | None = None, supplier: str | None = None, supplier_batch: str | None = None):
	if frappe.db.exists("Batch", batch_id):
		return batch_id
	doc = frappe.get_doc(
		{
			"doctype": "Batch",
			"batch_id": batch_id,
			"item": item_code,
			"manufacturing_date": nowdate(),
			"expiry_date": add_days(nowdate(), 180),
			"ob_source_batch_no": source_batch,
			"supplier": supplier,
			"ob_supplier_batch_no": supplier_batch,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def _create_qi(item_code: str, batch_no: str, inspection_type: str, ref_type: str, ref_name: str, template: str, readings: list[dict], child_row: str | None = None):
	qi = frappe.get_doc(
		{
			"doctype": "Quality Inspection",
			"company": COMPANY,
			"inspection_type": inspection_type,
			"reference_type": ref_type,
			"reference_name": ref_name,
			"child_row_reference": child_row,
			"item_code": item_code,
			"batch_no": batch_no,
			"sample_size": 5,
			"status": "Accepted",
			"inspected_by": "Administrator",
			"quality_inspection_template": template,
			"manual_inspection": 1,
			"readings": readings,
		}
	)
	qi.insert(ignore_permissions=True)
	qi.submit()
	return qi.name


def _run_stage_wo(item_code: str, qty: float, src_wh: str, wip_wh: str, tgt_wh: str, in_batch: str | None, out_batch: str, cake_batch: str | None = None, actual_fg_qty: float | None = None, actual_cake_qty: float | None = None, loss_qty: float = 0.0, loss_reason: str | None = None):
	from erpnext.manufacturing.doctype.work_order.work_order import make_stock_entry

	bom_no = frappe.db.get_value("BOM", {"item": item_code, "is_default": 1, "docstatus": 1}, "name")
	wo = frappe.get_doc(
		{
			"doctype": "Work Order",
			"production_item": item_code,
			"stock_uom": frappe.db.get_value("Item", item_code, "stock_uom"),
			"bom_no": bom_no,
			"qty": qty,
			"company": COMPANY,
			"source_warehouse": src_wh,
			"wip_warehouse": wip_wh,
			"fg_warehouse": tgt_wh,
			"scrap_warehouse": wh("Scrap"),
			"use_multi_level_bom": 0,
		}
	)
	wo.set_work_order_operations()
	wo.insert(ignore_permissions=True)
	wo.submit()

	se_xfer = frappe.get_doc(make_stock_entry(wo.name, "Material Transfer for Manufacture", qty=qty))
	for row in se_xfer.items:
		if row.item_code.startswith("PKG-"):
			row.s_warehouse = wh("Packing Material")
		else:
			row.s_warehouse = src_wh
			if in_batch:
				row.use_serial_batch_fields = 1
				row.batch_no = in_batch
		row.t_warehouse = wip_wh
	se_xfer.insert(ignore_permissions=True)
	se_xfer.submit()

	for jc_name in frappe.get_all("Job Card", filters={"work_order": wo.name}, pluck="name", order_by="sequence_id asc"):
		jc = frappe.get_doc("Job Card", jc_name)
		jc_completed = actual_fg_qty if (actual_fg_qty is not None and jc.operation == "Oil Extraction") else qty
		jc_loss = flt(qty - jc_completed) if (actual_fg_qty is not None and jc.operation == "Oil Extraction") else 0.0
		jc.append("time_logs", {"from_time": f"{nowdate()} 09:00:00", "to_time": f"{nowdate()} 10:00:00", "time_in_mins": 60, "completed_qty": jc_completed})
		if jc_loss > 0:
			jc.process_loss_qty = jc_loss
		if jc.operation == "Oil Extraction" and loss_qty > 0:
			jc.ob_issued_material_qty = 100.0
			jc.ob_oil_output_qty = actual_fg_qty or qty
			jc.ob_oil_cake_qty = actual_cake_qty or 0.0
			jc.ob_material_loss_qty = loss_qty
			jc.ob_loss_reason = loss_reason or "Moisture / Dust Loss"
		jc.save(ignore_permissions=True)
		jc.submit()

	se_mfg = frappe.get_doc(make_stock_entry(wo.name, "Manufacture", qty=qty))
	if actual_fg_qty is not None and flt(qty - actual_fg_qty) > 0:
		se_mfg.process_loss_qty = flt(qty - actual_fg_qty)
	if loss_qty > 0:
		se_mfg.ob_loss_reason = loss_reason or "Moisture / Dust Loss"
	for row in se_mfg.items:
		if row.s_warehouse and not row.t_warehouse and in_batch and not row.item_code.startswith("PKG-"):
			row.use_serial_batch_fields = 1
			row.batch_no = in_batch
		elif row.is_finished_item:
			row.use_serial_batch_fields = 1
			row.batch_no = out_batch
			row.t_warehouse = tgt_wh
			if actual_fg_qty is not None:
				row.qty = actual_fg_qty
				row.transfer_qty = actual_fg_qty
		elif row.t_warehouse and row.item_code == "BP-GROUNDNUT-OIL-CAKE":
			row.use_serial_batch_fields = 1
			row.batch_no = cake_batch
			row.t_warehouse = wh("By-product")
			if actual_cake_qty is not None:
				row.qty = actual_cake_qty
				row.transfer_qty = actual_cake_qty
	se_mfg.insert(ignore_permissions=True)
	se_mfg.submit()
	return wo


def run_demo_workflow():
	"""Execute full Section 20 demo: PO -> QI -> PR -> PI -> Cleaning -> Extraction -> Filtration -> Packing -> Sales."""
	if frappe.db.exists("Work Order", {"production_item": "FG-GROUNDNUT-OIL-1L", "docstatus": 1}):
		return

	supplier = "Pollachi Agro Traders Pvt Ltd"
	today = nowdate()
	gn_batch = _ensure_batch("GN-001", "RM-GROUNDNUT-KERNELS", supplier=supplier, supplier_batch="PAT-GN-2611")
	cgn_batch = _ensure_batch("CGN-001", "SF-CLEANED-GROUNDNUT", source_batch=gn_batch)
	co_batch = _ensure_batch("CO-001", "SF-CRUDE-GROUNDNUT-OIL", source_batch=cgn_batch)
	oc_batch = _ensure_batch("OC-001", "BP-GROUNDNUT-OIL-CAKE", source_batch=cgn_batch)
	fo_batch = _ensure_batch("FO-001", "SF-FILTERED-GROUNDNUT-OIL", source_batch=co_batch)
	fg_batch = _ensure_batch("FG-001", "FG-GROUNDNUT-OIL-1L", source_batch=fo_batch)

	po = frappe.get_doc(
		{
			"doctype": "Purchase Order",
			"supplier": supplier,
			"company": COMPANY,
			"transaction_date": today,
			"schedule_date": add_days(today, 1),
			"items": [
				{"item_code": "RM-GROUNDNUT-KERNELS", "qty": 200, "rate": 110.0, "warehouse": wh("Raw Material")},
				{"item_code": "PKG-1L-BOTTLE", "qty": 100, "rate": 12.0, "warehouse": wh("Packing Material")},
				{"item_code": "PKG-BOTTLE-CAP", "qty": 100, "rate": 2.0, "warehouse": wh("Packing Material")},
				{"item_code": "PKG-BRAND-LABEL", "qty": 100, "rate": 3.0, "warehouse": wh("Packing Material")},
				{"item_code": "PKG-CARTON-BOX", "qty": 20, "rate": 30.0, "warehouse": wh("Packing Material")},
			],
		}
	)
	po.insert(ignore_permissions=True)
	po.submit()

	from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_invoice, make_purchase_receipt

	pr = make_purchase_receipt(po.name)
	pr.posting_date = today
	for row in pr.items:
		if row.item_code == "RM-GROUNDNUT-KERNELS":
			row.use_serial_batch_fields = 1
			row.batch_no = gn_batch
	pr.insert(ignore_permissions=True)

	gn_row = next(r for r in pr.items if r.item_code == "RM-GROUNDNUT-KERNELS")
	qi_in = _create_qi(
		"RM-GROUNDNUT-KERNELS",
		gn_batch,
		"Incoming",
		"Purchase Receipt",
		pr.name,
		"Oil Raw Material Receipt",
		[
			{"specification": "Moisture %", "numeric": 1, "min_value": 4.0, "max_value": 9.0, "reading_1": "7.2", "status": "Accepted"},
			{"specification": "Damage %", "numeric": 1, "min_value": 0.0, "max_value": 2.0, "reading_1": "0.8", "status": "Accepted"},
			{"specification": "Impurities %", "numeric": 1, "min_value": 0.0, "max_value": 2.0, "reading_1": "1.1", "status": "Accepted"},
		],
		child_row=gn_row.name,
	)
	pr.reload()
	for row in pr.items:
		if row.item_code == "RM-GROUNDNUT-KERNELS":
			row.quality_inspection = qi_in
	pr.save(ignore_permissions=True)
	pr.submit()

	pi = make_purchase_invoice(po.name)
	pi.posting_date = today
	pi.bill_no = "PAT-2026-001"
	pi.bill_date = today
	pi.insert(ignore_permissions=True)
	pi.submit()

	# Stage 1: Cleaning (100 Kg -> 98 Kg Cleaned Groundnut)
	_run_stage_wo("SF-CLEANED-GROUNDNUT", 98.0, wh("Raw Material"), wh("Work In Progress (WIP)"), wh("Work In Progress (WIP)"), gn_batch, cgn_batch)

	# Ensure 100 Kg Cleaned Groundnut available for Section 8/16 demo ratios (40 expected, 38 actual oil + 59 cake + 3 loss)
	se_topup = frappe.get_doc(
		{
			"doctype": "Stock Entry",
			"stock_entry_type": "Material Receipt",
			"company": COMPANY,
			"posting_date": today,
			"items": [{"item_code": "SF-CLEANED-GROUNDNUT", "qty": 2.0, "t_warehouse": wh("Work In Progress (WIP)"), "basic_rate": 115.0, "use_serial_batch_fields": 1, "batch_no": cgn_batch}],
		}
	)
	se_topup.insert(ignore_permissions=True)
	se_topup.submit()

	# Stage 2: Extraction (100 Kg Cleaned Groundnut -> 38 Kg Crude Oil + 59 Kg Oil Cake + 3 Kg Loss -> 3% / alert if >3%)
	_run_stage_wo(
		"SF-CRUDE-GROUNDNUT-OIL",
		40.0,
		wh("Work In Progress (WIP)"),
		wh("Work In Progress (WIP)"),
		wh("Bulk Oil Tank 1"),
		cgn_batch,
		co_batch,
		cake_batch=oc_batch,
		actual_fg_qty=38.0,
		actual_cake_qty=59.0,
		loss_qty=3.0,
		loss_reason="Expeller Cake Loss",
	)

	# Stage 3: Filtration (38 Kg Crude Oil -> 37.05 Kg Filtered Oil in Tank 2)
	_run_stage_wo("SF-FILTERED-GROUNDNUT-OIL", 37.05, wh("Bulk Oil Tank 1"), wh("Work In Progress (WIP)"), wh("Bulk Oil Tank 2"), co_batch, fo_batch)

	# After Filtration Quality Inspection (required before packing)
	_create_qi(
		"SF-FILTERED-GROUNDNUT-OIL",
		fo_batch,
		"In Process",
		"Stock Entry",
		frappe.get_all("Stock Entry", filters={"purpose": "Manufacture", "docstatus": 1}, order_by="creation desc", limit=1, pluck="name")[0],
		"After Filtration Inspection",
		[
			{"specification": "Clarity", "numeric": 0, "value": "Clear", "reading_value": "Clear", "status": "Accepted"},
			{"specification": "Sediment %", "numeric": 1, "min_value": 0.0, "max_value": 0.1, "reading_1": "0.02", "status": "Accepted"},
			{"specification": "Acidity %", "numeric": 1, "min_value": 0.0, "max_value": 1.0, "reading_1": "0.45", "status": "Accepted"},
		],
	)

	# Stage 4: Packing 30 bottles of 1L Groundnut Oil (uses 30 * 0.915 = 27.45 Kg Filtered Oil)
	_run_stage_wo("FG-GROUNDNUT-OIL-1L", 30.0, wh("Bulk Oil Tank 2"), wh("Work In Progress (WIP)"), wh("Finished Goods"), fo_batch, fg_batch)

	# Sales Order -> Delivery Note -> Sales Invoice (Packed Oil + Oil Cake)
	so = frappe.get_doc(
		{
			"doctype": "Sales Order",
			"customer": "Kovai Supermarkets Pvt Ltd",
			"company": COMPANY,
			"transaction_date": today,
			"delivery_date": add_days(today, 3),
			"selling_price_list": "Wholesale Price List",
			"items": [{"item_code": "FG-GROUNDNUT-OIL-1L", "qty": 20, "warehouse": wh("Finished Goods")}],
		}
	)
	so.insert(ignore_permissions=True)
	so.submit()

	from erpnext.selling.doctype.sales_order.sales_order import make_delivery_note, make_sales_invoice

	dn = make_delivery_note(so.name)
	dn.posting_date = today
	for row in dn.items:
		row.use_serial_batch_fields = 1
		row.batch_no = fg_batch
	dn.insert(ignore_permissions=True)
	dn.submit()

	si = make_sales_invoice(so.name)
	si.posting_date = today
	si.insert(ignore_permissions=True)
	si.submit()

	# Also sell 20 Kg Oil Cake by-product
	dn_cake = frappe.get_doc(
		{
			"doctype": "Delivery Note",
			"customer": "Salem Agro Feeds",
			"company": COMPANY,
			"posting_date": today,
			"items": [{"item_code": "BP-GROUNDNUT-OIL-CAKE", "qty": 20, "rate": 32.3, "warehouse": wh("By-product"), "use_serial_batch_fields": 1, "batch_no": oc_batch}],
		}
	)
	dn_cake.insert(ignore_permissions=True)
	dn_cake.submit()
	frappe.db.commit()


def run_all():
	setup_all_masters()
	run_demo_workflow()
