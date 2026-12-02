import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import flt, nowdate

from ob_oils.setup_masters import COMPANY, setup_all_masters, wh


class TestOBOils(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		setup_all_masters()

	def test_custom_fields_dock_workspace_and_density(self):
		self.assertTrue(frappe.db.exists("DocType", "OB Oils Settings"))
		self.assertTrue(frappe.db.exists("Workspace", "OB Oils"))
		self.assertTrue(frappe.db.exists("Dock", "ob_oils"))
		self.assertTrue(frappe.db.exists("Sidebar", "OB Oils"))

		dock_links = [row.link_to for row in frappe.get_doc("Dock", "ob_oils").items]
		self.assertEqual(
			dock_links,
			[
				"OB Oils",
				"Oil Masters",
				"Oil Buying",
				"Oil Manufacturing",
				"Oil Quality and Stock",
				"Oil Selling",
				"Oil Reports",
				"Oil Setup",
			],
		)
		for removed_sb in ("Oil Accounts", "Oil CRM", "Oil India Compliance"):
			self.assertFalse(frappe.db.exists("Sidebar", removed_sb), removed_sb)

		report_sb_links = [row.link_to or row.label for row in frappe.get_doc("Sidebar", "Oil Reports").items]
		self.assertNotIn("Standard ERPNext Reports", report_sb_links)
		self.assertNotIn("Stock Balance", report_sb_links)
		self.assertNotIn("GST HSN Code", [row.link_to for row in frappe.get_doc("Sidebar", "Oil Masters").items])
		self.assertNotIn("Stock Balance", [row.link_to for row in frappe.get_doc("Sidebar", "Oil Quality and Stock").items])
		for cf in (
			"Item-ob_oil_density_kg_per_l",
			"Warehouse-ob_tank_capacity_kg",
			"Warehouse-ob_tank_oil_stage",
			"Work Order-ob_expected_oil_yield_pct",
			"Job Card-ob_batch_no",
		):
			self.assertTrue(frappe.db.exists("Custom Field", cf), cf)

		for nc in (
			"Total Oil Tank Stock",
			"Avg Oil Extraction Yield",
			"Oil Cake Produced",
			"Stage Manufacturing Loss",
			"Open Oil Work Orders",
			"Pending Quality Inspections",
			"Total Oil Sales Revenue",
		):
			self.assertTrue(frappe.db.exists("Number Card", nc), nc)

		for ch in (
			"Daily Oil Production Chart",
			"Tank-wise Oil Stock Chart",
			"Stage-wise Manufacturing Loss Chart",
			"Oil Sales and Profit Chart",
		):
			self.assertTrue(frappe.db.exists("Dashboard Chart", ch), ch)

		item_500 = frappe.get_doc("Item", "FG-GROUNDNUT-OIL-500ML")
		self.assertEqual(flt(item_500.ob_net_oil_weight_kg, 4), 0.4575)
		self.assertEqual(flt(next((u.conversion_factor for u in item_500.uoms if u.uom == "Litre"), 0), 4), 2.0)

		item_1l = frappe.get_doc("Item", "FG-GROUNDNUT-OIL-1L")
		self.assertEqual(flt(item_1l.ob_net_oil_weight_kg, 4), 0.915)
		self.assertEqual(flt(next((u.conversion_factor for u in item_1l.uoms if u.uom == "Litre"), 0), 4), 1.0)

		item_5l = frappe.get_doc("Item", "FG-GROUNDNUT-OIL-5L")
		self.assertEqual(flt(item_5l.ob_net_oil_weight_kg, 4), 4.575)

		item_15l = frappe.get_doc("Item", "FG-GROUNDNUT-OIL-15L")
		self.assertEqual(flt(item_15l.ob_net_oil_weight_kg, 4), 13.725)

		crude_oil = frappe.get_doc("Item", "SF-CRUDE-GROUNDNUT-OIL")
		self.assertEqual(flt(next((u.conversion_factor for u in crude_oil.uoms if u.uom == "Litre"), 0), 4), 0.915)

	def test_rejected_warehouse_release_and_delivery_blocked(self):
		batch_id = "TEST-REJ-GN-01"
		if not frappe.db.exists("Batch", batch_id):
			frappe.get_doc({"doctype": "Batch", "batch_id": batch_id, "item": "RM-GROUNDNUT-KERNELS"}).insert(
				ignore_permissions=True
			)

		se_in = frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": "Material Receipt",
				"company": COMPANY,
				"posting_date": nowdate(),
				"items": [
					{
						"item_code": "RM-GROUNDNUT-KERNELS",
						"qty": 10,
						"t_warehouse": wh("Rejected Material"),
						"basic_rate": 100,
						"use_serial_batch_fields": 1,
						"batch_no": batch_id,
					}
				],
			}
		)
		se_in.insert(ignore_permissions=True)
		se_in.submit()

		# Transferring out of Rejected Material without Accepted QI must fail
		se_out = frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": "Material Transfer",
				"company": COMPANY,
				"posting_date": nowdate(),
				"items": [
					{
						"item_code": "RM-GROUNDNUT-KERNELS",
						"qty": 5,
						"s_warehouse": wh("Rejected Material"),
						"t_warehouse": wh("Raw Material"),
						"use_serial_batch_fields": 1,
						"batch_no": batch_id,
					}
				],
			}
		)
		self.assertRaises(frappe.ValidationError, se_out.insert)

		# Direct Delivery Note from Rejected Material must fail
		dn = frappe.get_doc(
			{
				"doctype": "Delivery Note",
				"customer": "Salem Agro Feeds",
				"company": COMPANY,
				"posting_date": nowdate(),
				"items": [
					{
						"item_code": "RM-GROUNDNUT-KERNELS",
						"qty": 5,
						"rate": 100,
						"warehouse": wh("Rejected Material"),
						"use_serial_batch_fields": 1,
						"batch_no": batch_id,
					}
				],
			}
		)
		self.assertRaises(frappe.ValidationError, dn.insert)

	def test_tank_capacity_and_excess_loss_notification(self):
		batch_id = "TEST-OIL-CO-01"
		if not frappe.db.exists("Batch", batch_id):
			frappe.get_doc({"doctype": "Batch", "batch_id": batch_id, "item": "SF-CRUDE-GROUNDNUT-OIL"}).insert(
				ignore_permissions=True
			)

		# Bulk Oil Tank 1 has capacity 5000 Kg; receiving 6000 Kg must fail
		se_over = frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": "Material Receipt",
				"company": COMPANY,
				"posting_date": nowdate(),
				"items": [
					{
						"item_code": "SF-CRUDE-GROUNDNUT-OIL",
						"qty": 6000,
						"t_warehouse": wh("Bulk Oil Tank 1"),
						"basic_rate": 240,
						"use_serial_batch_fields": 1,
						"batch_no": batch_id,
					}
				],
			}
		)
		self.assertRaises(frappe.ValidationError, se_over.insert)

		# Job Card excess loss (> 3%) requires loss reason and notifies supervisor
		seed_batch = "TEST-CGN-01"
		if not frappe.db.exists("Batch", seed_batch):
			frappe.get_doc({"doctype": "Batch", "batch_id": seed_batch, "item": "SF-CLEANED-GROUNDNUT"}).insert(
				ignore_permissions=True
			)
		se_seed = frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": "Material Receipt",
				"company": COMPANY,
				"posting_date": nowdate(),
				"items": [
					{
						"item_code": "SF-CLEANED-GROUNDNUT",
						"qty": 100,
						"t_warehouse": wh("Work In Progress (WIP)"),
						"basic_rate": 115,
						"use_serial_batch_fields": 1,
						"batch_no": seed_batch,
					}
				],
			}
		)
		se_seed.insert(ignore_permissions=True)
		se_seed.submit()

		bom_no = frappe.db.get_value("BOM", {"item": "SF-CRUDE-GROUNDNUT-OIL", "is_default": 1, "docstatus": 1}, "name")
		wo = frappe.get_doc(
			{
				"doctype": "Work Order",
				"production_item": "SF-CRUDE-GROUNDNUT-OIL",
				"stock_uom": "Kg",
				"bom_no": bom_no,
				"qty": 40,
				"company": COMPANY,
				"source_warehouse": wh("Work In Progress (WIP)"),
				"wip_warehouse": wh("Work In Progress (WIP)"),
				"fg_warehouse": wh("Bulk Oil Tank 1"),
				"scrap_warehouse": wh("Scrap"),
				"use_multi_level_bom": 0,
			}
		)
		wo.set_work_order_operations()
		wo.insert(ignore_permissions=True)
		self.assertEqual(flt(wo.ob_expected_oil_yield_pct, 2), 40.0)
		wo.submit()

		dry_jc_name = frappe.db.get_value("Job Card", {"work_order": wo.name, "operation": "Drying / Roasting"}, "name")
		dry_jc = frappe.get_doc("Job Card", dry_jc_name)
		dry_jc.ob_batch_no = seed_batch
		dry_jc.append("time_logs", {"from_time": f"{nowdate()} 07:00:00", "to_time": f"{nowdate()} 08:00:00", "time_in_mins": 60, "completed_qty": 40})
		dry_jc.save(ignore_permissions=True)
		self.assertEqual(dry_jc.batch_no, seed_batch)
		dry_jc.submit()

		jc_name = frappe.db.get_value("Job Card", {"work_order": wo.name, "operation": "Oil Extraction"}, "name")
		jc = frappe.get_doc("Job Card", jc_name)
		jc.ob_issued_material_qty = 100
		jc.ob_oil_output_qty = 37
		jc.ob_material_loss_qty = 4
		jc.process_loss_qty = 3
		jc.append("time_logs", {"from_time": f"{nowdate()} 08:00:00", "to_time": f"{nowdate()} 09:00:00", "time_in_mins": 60, "completed_qty": 37})
		self.assertRaises(frappe.ValidationError, jc.save)

		jc.reload()
		jc.ob_issued_material_qty = 100
		jc.ob_oil_output_qty = 37
		jc.ob_material_loss_qty = 4
		jc.process_loss_qty = 3
		jc.ob_loss_reason = "Expeller Cake Loss"
		jc.append("time_logs", {"from_time": f"{nowdate()} 08:00:00", "to_time": f"{nowdate()} 09:00:00", "time_in_mins": 60, "completed_qty": 37})
		jc.save(ignore_permissions=True)
		self.assertEqual(flt(jc.ob_actual_yield_pct, 2), 37.0)
		self.assertEqual(flt(jc.ob_material_loss_pct, 2), 4.0)
		jc.submit()

		self.assertTrue(frappe.db.exists("Notification Log", {"document_type": "Job Card", "document_name": jc.name}))

	def test_filtered_oil_requires_qc_before_packing(self):
		untested_fo = "TEST-FO-UNQC-01"
		if not frappe.db.exists("Batch", untested_fo):
			frappe.get_doc({"doctype": "Batch", "batch_id": untested_fo, "item": "SF-FILTERED-GROUNDNUT-OIL"}).insert(
				ignore_permissions=True
			)
		se_fo_in = frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": "Material Receipt",
				"company": COMPANY,
				"posting_date": nowdate(),
				"items": [
					{
						"item_code": "SF-FILTERED-GROUNDNUT-OIL",
						"qty": 10,
						"t_warehouse": wh("Bulk Oil Tank 2"),
						"basic_rate": 255,
						"use_serial_batch_fields": 1,
						"batch_no": untested_fo,
					}
				],
			}
		)
		se_fo_in.insert(ignore_permissions=True)
		se_fo_in.submit()
		bom_pack = frappe.db.get_value("BOM", {"item": "FG-GROUNDNUT-OIL-1L", "is_default": 1, "docstatus": 1}, "name")
		se_pack = frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": "Manufacture",
				"company": COMPANY,
				"posting_date": nowdate(),
				"from_bom": 1,
				"bom_no": bom_pack,
				"fg_completed_qty": 10,
				"items": [
					{
						"item_code": "SF-FILTERED-GROUNDNUT-OIL",
						"qty": 9.15,
						"s_warehouse": wh("Bulk Oil Tank 2"),
						"use_serial_batch_fields": 1,
						"batch_no": untested_fo,
					},
					{"item_code": "PKG-1L-BOTTLE", "qty": 10, "s_warehouse": wh("Packing Material")},
					{"item_code": "PKG-BOTTLE-CAP", "qty": 10, "s_warehouse": wh("Packing Material")},
					{"item_code": "PKG-BRAND-LABEL", "qty": 10, "s_warehouse": wh("Packing Material")},
					{"item_code": "PKG-CARTON-BOX", "qty": 1, "s_warehouse": wh("Packing Material")},
					{"item_code": "FG-GROUNDNUT-OIL-1L", "qty": 10, "t_warehouse": wh("Finished Goods"), "is_finished_item": 1},
				],
			}
		)
		with self.assertRaisesRegex(frappe.ValidationError, "Accepted Quality Inspection"):
			se_pack.insert()

	def test_tank_stage_bom_byproduct_rejected_qi_and_batch_chain(self):
		# Extraction BOM without By-Product row must fail validation
		bad_bom = frappe.get_doc(
			{
				"doctype": "BOM",
				"item": "SF-CRUDE-GROUNDNUT-OIL",
				"company": COMPANY,
				"quantity": 40.0,
				"is_active": 1,
				"items": [{"item_code": "SF-CLEANED-GROUNDNUT", "qty": 100.0, "uom": "Kg", "source_warehouse": wh("Work In Progress (WIP)")}],
				"secondary_items": [],
			}
		)
		with self.assertRaisesRegex(frappe.ValidationError, "Oil Extraction BOM"):
			bad_bom.insert(ignore_permissions=True)

		# Receiving Filtered Oil into Crude Oil tank (Bulk Oil Tank 1) must fail
		filtered_batch = "TEST-FO-STAGE-01"
		if not frappe.db.exists("Batch", filtered_batch):
			frappe.get_doc({"doctype": "Batch", "batch_id": filtered_batch, "item": "SF-FILTERED-GROUNDNUT-OIL"}).insert(ignore_permissions=True)
		bad_tank_se = frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": "Material Receipt",
				"company": COMPANY,
				"posting_date": nowdate(),
				"items": [
					{
						"item_code": "SF-FILTERED-GROUNDNUT-OIL",
						"qty": 5,
						"t_warehouse": wh("Bulk Oil Tank 1"),
						"basic_rate": 255,
						"use_serial_batch_fields": 1,
						"batch_no": filtered_batch,
					}
				],
			}
		)
		with self.assertRaisesRegex(frappe.ValidationError, "designated for"):
			bad_tank_se.insert(ignore_permissions=True)

		# Routing Oil Cake into Scrap warehouse during Manufacture must fail
		bad_cake_se = frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": "Manufacture",
				"company": COMPANY,
				"posting_date": nowdate(),
				"items": [
					{"item_code": "SF-CLEANED-GROUNDNUT", "qty": 10, "s_warehouse": wh("Work In Progress (WIP)")},
					{"item_code": "SF-CRUDE-GROUNDNUT-OIL", "qty": 4, "t_warehouse": wh("Bulk Oil Tank 1"), "is_finished_item": 1},
					{"item_code": "BP-GROUNDNUT-OIL-CAKE", "qty": 6, "t_warehouse": wh("Scrap"), "secondary_item_type": "By-Product"},
				],
			}
		)
		with self.assertRaisesRegex(frappe.ValidationError, "Oil Cake by-product"):
			bad_cake_se.insert(ignore_permissions=True)

		# Rejected QI batch even in normal Raw Material warehouse must be blocked on transfer & delivery
		rej_norm_batch = "TEST-QI-REJ-NORM-01"
		if not frappe.db.exists("Batch", rej_norm_batch):
			frappe.get_doc({"doctype": "Batch", "batch_id": rej_norm_batch, "item": "RM-GROUNDNUT-KERNELS"}).insert(ignore_permissions=True)
		se_rm_in = frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": "Material Receipt",
				"company": COMPANY,
				"posting_date": nowdate(),
				"items": [
					{
						"item_code": "RM-GROUNDNUT-KERNELS",
						"qty": 10,
						"t_warehouse": wh("Raw Material"),
						"basic_rate": 110,
						"use_serial_batch_fields": 1,
						"batch_no": rej_norm_batch,
					}
				],
			}
		)
		se_rm_in.insert(ignore_permissions=True)
		se_rm_in.submit()

		param = frappe.get_all("Quality Inspection Parameter", limit=1, pluck="name")[0]
		qi = frappe.get_doc(
			{
				"doctype": "Quality Inspection",
				"company": COMPANY,
				"inspection_type": "Incoming",
				"reference_type": "Stock Entry",
				"reference_name": se_rm_in.name,
				"item_code": "RM-GROUNDNUT-KERNELS",
				"batch_no": rej_norm_batch,
				"sample_size": 5,
				"status": "Rejected",
				"inspected_by": "Administrator",
				"manual_inspection": 1,
				"readings": [{"specification": param, "numeric": 1, "min_value": 0, "max_value": 8, "reading_1": "15", "status": "Rejected"}],
			}
		)
		qi.insert(ignore_permissions=True)
		qi.submit()

		se_rej_xfer = frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": "Material Transfer",
				"company": COMPANY,
				"posting_date": nowdate(),
				"items": [
					{
						"item_code": "RM-GROUNDNUT-KERNELS",
						"qty": 5,
						"s_warehouse": wh("Raw Material"),
						"t_warehouse": wh("Work In Progress (WIP)"),
						"use_serial_batch_fields": 1,
						"batch_no": rej_norm_batch,
					}
				],
			}
		)
		with self.assertRaisesRegex(frappe.ValidationError, "failed Quality Inspection"):
			se_rej_xfer.insert(ignore_permissions=True)

		dn_rej = frappe.get_doc(
			{
				"doctype": "Delivery Note",
				"customer": "Salem Agro Feeds",
				"company": COMPANY,
				"posting_date": nowdate(),
				"items": [
					{
						"item_code": "RM-GROUNDNUT-KERNELS",
						"qty": 5,
						"rate": 110,
						"warehouse": wh("Raw Material"),
						"use_serial_batch_fields": 1,
						"batch_no": rej_norm_batch,
					}
				],
			}
		)
		with self.assertRaisesRegex(frappe.ValidationError, "failed Quality Inspection"):
			dn_rej.insert(ignore_permissions=True)

		# Auto source-batch propagation on Manufacture submit
		src_b, out_b, cake_b = "TEST-SRC-CLEAN-01", "TEST-OUT-CRUDE-01", "TEST-OUT-CAKE-01"
		for b_id, it in ((src_b, "SF-CLEANED-GROUNDNUT"), (out_b, "SF-CRUDE-GROUNDNUT-OIL"), (cake_b, "BP-GROUNDNUT-OIL-CAKE")):
			if not frappe.db.exists("Batch", b_id):
				frappe.get_doc({"doctype": "Batch", "batch_id": b_id, "item": it}).insert(ignore_permissions=True)

		se_clean_in = frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": "Material Receipt",
				"company": COMPANY,
				"posting_date": nowdate(),
				"items": [
					{
						"item_code": "SF-CLEANED-GROUNDNUT",
						"qty": 100,
						"t_warehouse": wh("Work In Progress (WIP)"),
						"basic_rate": 115,
						"use_serial_batch_fields": 1,
						"batch_no": src_b,
					}
				],
			}
		)
		se_clean_in.insert(ignore_permissions=True)
		se_clean_in.submit()

		bom_co = frappe.db.get_value("BOM", {"item": "SF-CRUDE-GROUNDNUT-OIL", "is_default": 1, "docstatus": 1}, "name")
		se_mfg = frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": "Manufacture",
				"company": COMPANY,
				"posting_date": nowdate(),
				"from_bom": 1,
				"bom_no": bom_co,
				"fg_completed_qty": 40,
				"items": [
					{
						"item_code": "SF-CLEANED-GROUNDNUT",
						"qty": 100,
						"s_warehouse": wh("Work In Progress (WIP)"),
						"use_serial_batch_fields": 1,
						"batch_no": src_b,
					},
					{
						"item_code": "SF-CRUDE-GROUNDNUT-OIL",
						"qty": 40,
						"t_warehouse": wh("Bulk Oil Tank 1"),
						"is_finished_item": 1,
						"use_serial_batch_fields": 1,
						"batch_no": out_b,
					},
					{
						"item_code": "BP-GROUNDNUT-OIL-CAKE",
						"qty": 58,
						"t_warehouse": wh("By-product"),
						"secondary_item_type": "By-Product",
						"use_serial_batch_fields": 1,
						"batch_no": cake_b,
					},
				],
			}
		)
		se_mfg.insert(ignore_permissions=True)
		se_mfg.submit()
		self.assertEqual(frappe.db.get_value("Batch", out_b, "ob_source_batch_no"), src_b)
		self.assertEqual(frappe.db.get_value("Batch", cake_b, "ob_source_batch_no"), src_b)

	def test_custom_reports_execute(self):
		from ob_oils.ob_oils.report.daily_oil_production.daily_oil_production import execute as daily_exec
		from ob_oils.ob_oils.report.oil_batch_expiry.oil_batch_expiry import execute as expiry_exec
		from ob_oils.ob_oils.report.oil_batch_traceability.oil_batch_traceability import execute as trace_exec
		from ob_oils.ob_oils.report.oil_cake_production.oil_cake_production import execute as cake_exec
		from ob_oils.ob_oils.report.oil_extraction_yield_and_loss.oil_extraction_yield_and_loss import execute as yield_exec
		from ob_oils.ob_oils.report.oil_machine_utilisation.oil_machine_utilisation import execute as util_exec
		from ob_oils.ob_oils.report.oil_packing_and_cost_summary.oil_packing_and_cost_summary import execute as pack_exec
		from ob_oils.ob_oils.report.oil_production_cost.oil_production_cost import execute as cost_exec
		from ob_oils.ob_oils.report.oil_sales_and_profit.oil_sales_and_profit import execute as sales_exec
		from ob_oils.ob_oils.report.stage_wise_manufacturing_loss.stage_wise_manufacturing_loss import execute as loss_exec
		from ob_oils.ob_oils.report.tank_wise_oil_stock.tank_wise_oil_stock import execute as tank_exec

		for fn in (
			daily_exec,
			expiry_exec,
			trace_exec,
			cake_exec,
			yield_exec,
			util_exec,
			pack_exec,
			cost_exec,
			sales_exec,
			loss_exec,
			tank_exec,
		):
			result = fn({"company": COMPANY})
			cols, rows = result[0], result[1]
			self.assertTrue(len(cols) > 0)
			self.assertIsInstance(rows, list)
