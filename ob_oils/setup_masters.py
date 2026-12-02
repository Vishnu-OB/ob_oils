import frappe

COMPANY = "OB Oils"
ABBR = "OBO"
CURRENCY = "INR"
COUNTRY = "India"
FISCAL_YEAR = "2026-2027"
FY_START = "2026-04-01"
FY_END = "2027-03-31"


def gstin_with_check_digit(prefix_14: str) -> str:
	chars = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
	total = 0
	for i, ch in enumerate(prefix_14):
		prod = chars.index(ch) * (2 if i % 2 else 1)
		total += (prod // 36) + (prod % 36)
	return prefix_14 + chars[(36 - (total % 36)) % 36]


COMPANY_GSTIN = gstin_with_check_digit("33AABCO5678G1Z")


def wh(name: str) -> str:
	return f"{name} - {ABBR}"


def get_or_create(doctype: str, filters: dict, values: dict, submit: bool = False):
	existing = frappe.db.get_value(doctype, filters, "name")
	if existing:
		return frappe.get_doc(doctype, existing)
	doc = frappe.get_doc({"doctype": doctype, **values})
	doc.insert(ignore_permissions=True)
	if submit and doc.docstatus == 0:
		doc.submit()
	return doc


def ensure_address(party_type: str, party_name: str, city: str, pincode: str, gstin: str):
	title = f"{party_name}-Billing"
	if frappe.db.exists("Address", title):
		return title
	return (
		frappe.get_doc(
			{
				"doctype": "Address",
				"address_title": party_name,
				"address_type": "Billing",
				"address_line1": f"Agro Oil Industrial Estate, {city}",
				"city": city,
				"state": "Tamil Nadu",
				"pincode": pincode,
				"country": COUNTRY,
				"gst_state": "Tamil Nadu",
				"gst_state_number": "33",
				"gstin": gstin,
				"gst_category": "Registered Regular",
				"is_primary_address": 1,
				"links": [{"link_doctype": party_type, "link_name": party_name}],
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


def setup_company_and_warehouses():
	"""Complete initial ERPNext setup and configure Company, UOMs, Warehouses, Oil Tanks, and Settings."""
	if not frappe.db.get_single_value("System Settings", "setup_complete"):
		from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

		setup_complete(
			{
				"currency": CURRENCY,
				"country": COUNTRY,
				"timezone": "Asia/Kolkata",
				"language": "en",
				"company_name": COMPANY,
				"company_abbr": ABBR,
				"fy_start_date": FY_START,
				"fy_end_date": FY_END,
				"chart_of_accounts": "India - Chart of Accounts",
				"full_name": "vishnu",
				"email": "vishnuelango23@gmail.com",
			}
		)
		frappe.db.commit()

	if not frappe.db.exists("Company", COMPANY):
		frappe.get_doc(
			{
				"doctype": "Company",
				"company_name": COMPANY,
				"abbr": ABBR,
				"default_currency": CURRENCY,
				"country": COUNTRY,
				"chart_of_accounts": "India - Chart of Accounts",
			}
		).insert(ignore_permissions=True)

	company = frappe.get_doc("Company", COMPANY)
	company.gstin = COMPANY_GSTIN
	company.gst_category = "Registered Regular"
	company.save(ignore_permissions=True)
	ensure_address("Company", COMPANY, "Pollachi", "642001", COMPANY_GSTIN)
	frappe.db.set_default("company", COMPANY)

	if not frappe.db.exists("Fiscal Year", FISCAL_YEAR):
		frappe.get_doc(
			{
				"doctype": "Fiscal Year",
				"year": FISCAL_YEAR,
				"year_start_date": FY_START,
				"year_end_date": FY_END,
				"companies": [{"company": COMPANY}],
			}
		).insert(ignore_permissions=True)

	for uom_name, whole in (("Kg", 0), ("Litre", 0), ("Nos", 1)):
		if not frappe.db.exists("UOM", uom_name):
			frappe.get_doc({"doctype": "UOM", "uom_name": uom_name, "must_be_whole_number": whole}).insert(
				ignore_permissions=True
			)
		else:
			frappe.db.set_value("UOM", uom_name, "must_be_whole_number", whole)

	parent_wh = wh("All Warehouses")
	warehouses = [
		("Raw Material", 0, 0.0, "", 0),
		("Work In Progress (WIP)", 0, 0.0, "", 0),
		("Bulk Oil", 0, 0.0, "", 0),
		("Bulk Oil Tank 1", 1, 5000.0, "Crude Oil", 0),
		("Bulk Oil Tank 2", 1, 5000.0, "Filtered Oil", 0),
		("Packing Material", 0, 0.0, "", 0),
		("Finished Goods", 0, 0.0, "", 0),
		("By-product", 0, 0.0, "", 0),
		("Rejected Material", 0, 0.0, "", 1),
		("Scrap", 0, 0.0, "", 0),
	]
	for wh_name, is_tank, capacity, tank_stage, is_rejected in warehouses:
		wh_doc = get_or_create(
			"Warehouse",
			{"warehouse_name": wh_name, "company": COMPANY},
			{
				"warehouse_name": wh_name,
				"company": COMPANY,
				"parent_warehouse": parent_wh,
				"is_group": 0,
				"ob_is_oil_tank": is_tank,
				"ob_tank_capacity_kg": capacity,
				"ob_tank_oil_stage": tank_stage,
				"is_rejected_warehouse": is_rejected,
			},
		)
		if tank_stage and not wh_doc.ob_tank_oil_stage:
			wh_doc.db_set("ob_tank_oil_stage", tank_stage, update_modified=False)

	settings = frappe.get_single("OB Oils Settings")
	settings.default_company = COMPANY
	settings.default_oil_density_kg_per_litre = 0.915
	settings.max_process_loss_percentage = 3.0
	settings.min_expected_oil_yield_percentage = 35.0
	settings.block_rejected_warehouse_release = 1
	settings.enforce_tank_capacity = 1
	settings.enforce_qc_before_packing = 1
	settings.notify_supervisor_on_excess_loss = 1
	settings.supervisor_role = "Manufacturing Manager"
	settings.supervisor_user = "Administrator"
	settings.save(ignore_permissions=True)

	stock_settings = frappe.get_single("Stock Settings")
	stock_settings.enable_serial_and_batch_no_for_item = 1
	stock_settings.use_serial_batch_fields = 1
	stock_settings.save(ignore_permissions=True)

	if frappe.db.exists("User", "Administrator") and frappe.db.exists("Workspace", "OB Oils"):
		frappe.db.set_value("User", "Administrator", "default_workspace", "OB Oils")
	frappe.db.commit()


def _ensure_hsn(code: str, description: str):
	if frappe.db.exists("DocType", "GST HSN Code") and not frappe.db.exists("GST HSN Code", code):
		frappe.get_doc({"doctype": "GST HSN Code", "hsn_code": code, "description": description}).insert(
			ignore_permissions=True
		)


def _set_item_price(item_code: str, price_list: str, rate: float):
	if not frappe.db.exists("Price List", price_list):
		return
	existing = frappe.db.get_value("Item Price", {"item_code": item_code, "price_list": price_list}, "name")
	if existing:
		frappe.db.set_value("Item Price", existing, "price_list_rate", rate)
		return
	frappe.get_doc(
		{
			"doctype": "Item Price",
			"item_code": item_code,
			"price_list": price_list,
			"price_list_rate": rate,
			"currency": CURRENCY,
		}
	).insert(ignore_permissions=True)


def setup_items_and_qc():
	"""Create Item Groups, Quality Inspection Templates, Oil Items, and Price Lists."""
	for param in (
		"Moisture %",
		"Damage %",
		"Impurities %",
		"Dust & Foreign Matter",
		"Oil Colour",
		"Oil Smell / Aroma",
		"Clarity",
		"Sediment %",
		"Acidity %",
		"Filling Quantity (ml)",
		"Leakage & Seal Check",
	):
		if not frappe.db.exists("Quality Inspection Parameter", param):
			frappe.get_doc({"doctype": "Quality Inspection Parameter", "parameter": param}).insert(
				ignore_permissions=True
			)

	templates = {
		"Oil Raw Material Receipt": [
			{"specification": "Moisture %", "numeric": 1, "min_value": 4.0, "max_value": 9.0},
			{"specification": "Damage %", "numeric": 1, "min_value": 0.0, "max_value": 2.0},
			{"specification": "Impurities %", "numeric": 1, "min_value": 0.0, "max_value": 2.0},
		],
		"After Cleaning Inspection": [
			{"specification": "Dust & Foreign Matter", "numeric": 0, "value": "Absent"},
		],
		"After Extraction Inspection": [
			{"specification": "Oil Colour", "numeric": 0, "value": "Golden Yellow"},
			{"specification": "Oil Smell / Aroma", "numeric": 0, "value": "Natural Groundnut"},
		],
		"After Filtration Inspection": [
			{"specification": "Clarity", "numeric": 0, "value": "Clear"},
			{"specification": "Sediment %", "numeric": 1, "min_value": 0.0, "max_value": 0.1},
			{"specification": "Acidity %", "numeric": 1, "min_value": 0.0, "max_value": 1.0},
		],
		"After Packing Inspection": [
			{"specification": "Filling Quantity (ml)", "numeric": 1, "min_value": 995.0, "max_value": 1005.0},
			{"specification": "Leakage & Seal Check", "numeric": 0, "value": "Pass"},
		],
	}
	for tpl_name, params in templates.items():
		get_or_create(
			"Quality Inspection Template",
			{"quality_inspection_template_name": tpl_name},
			{"quality_inspection_template_name": tpl_name, "item_quality_inspection_parameter": params},
		)

	for group in ("Raw Material", "Semi-Finished", "Packing Material", "Finished Goods", "By-product"):
		get_or_create(
			"Item Group",
			{"item_group_name": group},
			{"item_group_name": group, "parent_item_group": "All Item Groups", "is_group": 0},
		)

	for pl_name in ("Retail Price List", "Wholesale Price List", "Distributor Price List", "Dealer Price List"):
		get_or_create(
			"Price List",
			{"price_list_name": pl_name},
			{"price_list_name": pl_name, "currency": CURRENCY, "selling": 1, "enabled": 1},
		)

	for code, desc in (
		("12024200", "Shelled groundnuts, whether or not broken"),
		("12074090", "Sesame seeds"),
		("12030000", "Copra"),
		("15081000", "Crude groundnut oil"),
		("15089091", "Edible groundnut oil"),
		("23050010", "Oil-cake and other solid residues of groundnut"),
		("39233090", "Plastic bottles, jars and caps"),
		("48211090", "Printed paper labels"),
		("48191010", "Corrugated paperboard boxes"),
	):
		_ensure_hsn(code, desc)

	items = [
		# code, name, group, uom, wh, hsn, rate, oil_type, stage, density, pack_l, batch, inspect_p, qi_tpl
		("RM-GROUNDNUT-KERNELS", "Groundnut Kernels", "Raw Material", "Kg", "Raw Material", "12024200", 110.0, "Groundnut", "Raw Seed / Kernel", 0.0, 0.0, 1, 1, "Oil Raw Material Receipt"),
		("RM-SESAME-SEEDS", "Sesame Seeds", "Raw Material", "Kg", "Raw Material", "12074090", 145.0, "Sesame", "Raw Seed / Kernel", 0.0, 0.0, 1, 0, None),
		("RM-COPRA", "Dried Coconut (Copra)", "Raw Material", "Kg", "Raw Material", "12030000", 130.0, "Coconut", "Raw Seed / Kernel", 0.0, 0.0, 1, 0, None),
		("SF-CLEANED-GROUNDNUT", "Cleaned Groundnut", "Semi-Finished", "Kg", "Work In Progress (WIP)", "12024200", 115.0, "Groundnut", "Cleaned Seed", 0.0, 0.0, 1, 0, "After Cleaning Inspection"),
		("SF-CRUDE-GROUNDNUT-OIL", "Crude Groundnut Oil", "Semi-Finished", "Kg", "Bulk Oil Tank 1", "15081000", 240.0, "Groundnut", "Crude Oil", 0.915, 0.0, 1, 0, "After Extraction Inspection"),
		("SF-FILTERED-GROUNDNUT-OIL", "Filtered Groundnut Oil", "Semi-Finished", "Kg", "Bulk Oil Tank 2", "15089091", 255.0, "Groundnut", "Filtered Oil", 0.915, 0.0, 1, 0, "After Filtration Inspection"),
		("PKG-500ML-BOTTLE", "Empty 500ml Bottle", "Packing Material", "Nos", "Packing Material", "39233090", 9.0, "Not Applicable", "Packing Material", 0.0, 0.0, 0, 0, None),
		("PKG-1L-BOTTLE", "Empty 1L Bottle", "Packing Material", "Nos", "Packing Material", "39233090", 12.0, "Not Applicable", "Packing Material", 0.0, 0.0, 0, 0, None),
		("PKG-5L-JAR", "Empty 5L Jar", "Packing Material", "Nos", "Packing Material", "39233090", 38.0, "Not Applicable", "Packing Material", 0.0, 0.0, 0, 0, None),
		("PKG-15L-TIN", "Empty 15L Tin", "Packing Material", "Nos", "Packing Material", "39233090", 95.0, "Not Applicable", "Packing Material", 0.0, 0.0, 0, 0, None),
		("PKG-BOTTLE-CAP", "Bottle Cap", "Packing Material", "Nos", "Packing Material", "39233090", 2.0, "Not Applicable", "Packing Material", 0.0, 0.0, 0, 0, None),
		("PKG-BRAND-LABEL", "Brand Label", "Packing Material", "Nos", "Packing Material", "48211090", 3.0, "Not Applicable", "Packing Material", 0.0, 0.0, 0, 0, None),
		("PKG-CARTON-BOX", "Carton Box", "Packing Material", "Nos", "Packing Material", "48191010", 30.0, "Not Applicable", "Packing Material", 0.0, 0.0, 0, 0, None),
		("FG-GROUNDNUT-OIL-500ML", "Groundnut Oil 500ml", "Finished Goods", "Nos", "Finished Goods", "15089091", 150.0, "Groundnut", "Packed Finished Oil", 0.915, 0.5, 1, 0, "After Packing Inspection"),
		("FG-GROUNDNUT-OIL-1L", "Groundnut Oil 1L", "Finished Goods", "Nos", "Finished Goods", "15089091", 290.0, "Groundnut", "Packed Finished Oil", 0.915, 1.0, 1, 0, "After Packing Inspection"),
		("FG-GROUNDNUT-OIL-5L", "Groundnut Oil 5L", "Finished Goods", "Nos", "Finished Goods", "15089091", 1400.0, "Groundnut", "Packed Finished Oil", 0.915, 5.0, 1, 0, "After Packing Inspection"),
		("FG-GROUNDNUT-OIL-15L", "Groundnut Oil 15L", "Finished Goods", "Nos", "Finished Goods", "15089091", 4100.0, "Groundnut", "Packed Finished Oil", 0.915, 15.0, 1, 0, "After Packing Inspection"),
		("BP-GROUNDNUT-OIL-CAKE", "Groundnut Oil Cake", "By-product", "Kg", "By-product", "23050010", 35.0, "Groundnut", "Oil Cake (By-Product)", 0.0, 0.0, 1, 0, None),
	]
	for code, name, grp, uom, wh_name, hsn, rate, oil_t, stage, density, pack_l, batched, insp_p, qi_tpl in items:
		item_doc = get_or_create(
			"Item",
			{"item_code": code},
			{
				"item_code": code,
				"item_name": name,
				"item_group": grp,
				"stock_uom": uom,
				"is_stock_item": 1,
				"valuation_rate": rate,
				"gst_hsn_code": hsn,
				"has_batch_no": batched,
				"create_new_batch": batched,
				"batch_number_series": f"{code[:4].replace('-', '')}-.####" if batched else None,
				"ob_oil_type": oil_t,
				"ob_processing_stage": stage,
				"ob_oil_density_kg_per_l": density,
				"ob_pack_size_litres": pack_l,
				"inspection_required_before_purchase": insp_p,
				"quality_inspection_template": qi_tpl,
				"item_defaults": [{"company": COMPANY, "default_warehouse": wh(wh_name)}],
			},
		)
		if density > 0 and not any(row.uom == "Litre" for row in item_doc.uoms):
			item_doc.save(ignore_permissions=True)
		if grp in ("Raw Material", "Packing Material"):
			_set_item_price(code, "Standard Buying", rate)

	for pl, mult in (("Retail Price List", 1.0), ("Wholesale Price List", 0.92), ("Distributor Price List", 0.88), ("Dealer Price List", 0.85)):
		_set_item_price("FG-GROUNDNUT-OIL-500ML", pl, round(150.0 * mult, 2))
		_set_item_price("FG-GROUNDNUT-OIL-1L", pl, round(290.0 * mult, 2))
		_set_item_price("FG-GROUNDNUT-OIL-5L", pl, round(1400.0 * mult, 2))
		_set_item_price("FG-GROUNDNUT-OIL-15L", pl, round(4100.0 * mult, 2))
		_set_item_price("BP-GROUNDNUT-OIL-CAKE", pl, round(38.0 * mult, 2))
	_set_item_price("FG-GROUNDNUT-OIL-500ML", "Standard Selling", 150.0)
	_set_item_price("FG-GROUNDNUT-OIL-1L", "Standard Selling", 290.0)
	_set_item_price("FG-GROUNDNUT-OIL-5L", "Standard Selling", 1400.0)
	_set_item_price("FG-GROUNDNUT-OIL-15L", "Standard Selling", 4100.0)
	_set_item_price("BP-GROUNDNUT-OIL-CAKE", "Standard Selling", 38.0)
	frappe.db.commit()


def setup_workstations_and_boms():
	"""Create Section 7 Workstations, Operations, Routings, and Section 8 stage-wise BOMs."""
	workstations = [
		("Seed Cleaning Machine", 1, 180.0),
		("Dryer / Roasting Machine", 1, 200.0),
		("Oil Expeller Machine", 1, 350.0),
		("Oil Filter Machine", 1, 220.0),
		("Quality Laboratory", 1, 150.0),
		("Filling Machine", 2, 180.0),
		("Packing Machine", 2, 140.0),
	]
	for ws_name, cap, rate in workstations:
		get_or_create(
			"Workstation",
			{"workstation_name": ws_name},
			{
				"workstation_name": ws_name,
				"production_capacity": cap,
				"hour_rate_electricity": rate * 0.30,
				"hour_rate_consumable": rate * 0.15,
				"hour_rate_rent": rate * 0.10,
				"hour_rate_labour": rate * 0.45,
				"hour_rate": rate,
			},
		)

	operations = [
		("Cleaning", "Seed Cleaning Machine", None),
		("Drying / Roasting", "Dryer / Roasting Machine", None),
		("Oil Extraction", "Oil Expeller Machine", "After Extraction Inspection"),
		("Filtration", "Oil Filter Machine", None),
		("Quality Testing", "Quality Laboratory", "After Filtration Inspection"),
		("Bottle Filling", "Filling Machine", None),
		("Sealing and Labelling", "Packing Machine", "After Packing Inspection"),
	]
	for op_name, ws_name, qi_tpl in operations:
		get_or_create(
			"Operation",
			{"name": op_name},
			{"name": op_name, "workstation": ws_name, "quality_inspection_template": qi_tpl},
		)

	routes = {
		"Oil Cleaning Route": [("Cleaning", "Seed Cleaning Machine", 20)],
		"Oil Extraction Route": [("Drying / Roasting", "Dryer / Roasting Machine", 25), ("Oil Extraction", "Oil Expeller Machine", 45)],
		"Oil Filtration Route": [("Filtration", "Oil Filter Machine", 20), ("Quality Testing", "Quality Laboratory", 15)],
		"Oil Packing Route": [("Bottle Filling", "Filling Machine", 10), ("Sealing and Labelling", "Packing Machine", 10)],
	}
	for r_name, steps in routes.items():
		if not frappe.db.exists("Routing", r_name):
			frappe.get_doc(
				{
					"doctype": "Routing",
					"routing_name": r_name,
					"operations": [
						{"operation": op, "workstation": ws, "sequence_id": i, "time_in_mins": mins, "batch_size": 1}
						for i, (op, ws, mins) in enumerate(steps, start=1)
					],
				}
			).insert(ignore_permissions=True)

	boms = [
		{
			"item": "SF-CLEANED-GROUNDNUT",
			"quantity": 98.0,
			"routing": "Oil Cleaning Route",
			"items": [{"item_code": "RM-GROUNDNUT-KERNELS", "qty": 100.0, "uom": "Kg", "source_warehouse": wh("Raw Material")}],
			"secondary_items": [],
		},
		{
			"item": "SF-CRUDE-GROUNDNUT-OIL",
			"quantity": 40.0,
			"routing": "Oil Extraction Route",
			"items": [{"item_code": "SF-CLEANED-GROUNDNUT", "qty": 100.0, "uom": "Kg", "source_warehouse": wh("Work In Progress (WIP)")}],
			"secondary_items": [
				{
					"item_code": "BP-GROUNDNUT-OIL-CAKE",
					"secondary_item_type": "By-Product",
					"qty": 58.0,
					"uom": "Kg",
					"valuation_type": "Valuation Rate",
				}
			],
		},
		{
			"item": "SF-FILTERED-GROUNDNUT-OIL",
			"quantity": 39.0,
			"routing": "Oil Filtration Route",
			"items": [{"item_code": "SF-CRUDE-GROUNDNUT-OIL", "qty": 40.0, "uom": "Kg", "source_warehouse": wh("Bulk Oil Tank 1")}],
			"secondary_items": [],
		},
		{
			"item": "FG-GROUNDNUT-OIL-1L",
			"quantity": 10.0,
			"routing": "Oil Packing Route",
			"items": [
				{"item_code": "SF-FILTERED-GROUNDNUT-OIL", "qty": 9.15, "uom": "Kg", "source_warehouse": wh("Bulk Oil Tank 2")},
				{"item_code": "PKG-1L-BOTTLE", "qty": 10, "uom": "Nos", "source_warehouse": wh("Packing Material")},
				{"item_code": "PKG-BOTTLE-CAP", "qty": 10, "uom": "Nos", "source_warehouse": wh("Packing Material")},
				{"item_code": "PKG-BRAND-LABEL", "qty": 10, "uom": "Nos", "source_warehouse": wh("Packing Material")},
				{"item_code": "PKG-CARTON-BOX", "qty": 1, "uom": "Nos", "source_warehouse": wh("Packing Material")},
			],
			"secondary_items": [],
		},
		{
			"item": "FG-GROUNDNUT-OIL-500ML",
			"quantity": 20.0,
			"routing": "Oil Packing Route",
			"items": [
				{"item_code": "SF-FILTERED-GROUNDNUT-OIL", "qty": 9.15, "uom": "Kg", "source_warehouse": wh("Bulk Oil Tank 2")},
				{"item_code": "PKG-500ML-BOTTLE", "qty": 20, "uom": "Nos", "source_warehouse": wh("Packing Material")},
				{"item_code": "PKG-BOTTLE-CAP", "qty": 20, "uom": "Nos", "source_warehouse": wh("Packing Material")},
				{"item_code": "PKG-BRAND-LABEL", "qty": 20, "uom": "Nos", "source_warehouse": wh("Packing Material")},
				{"item_code": "PKG-CARTON-BOX", "qty": 1, "uom": "Nos", "source_warehouse": wh("Packing Material")},
			],
			"secondary_items": [],
		},
		{
			"item": "FG-GROUNDNUT-OIL-5L",
			"quantity": 4.0,
			"routing": "Oil Packing Route",
			"items": [
				{"item_code": "SF-FILTERED-GROUNDNUT-OIL", "qty": 18.30, "uom": "Kg", "source_warehouse": wh("Bulk Oil Tank 2")},
				{"item_code": "PKG-5L-JAR", "qty": 4, "uom": "Nos", "source_warehouse": wh("Packing Material")},
				{"item_code": "PKG-BOTTLE-CAP", "qty": 4, "uom": "Nos", "source_warehouse": wh("Packing Material")},
				{"item_code": "PKG-BRAND-LABEL", "qty": 4, "uom": "Nos", "source_warehouse": wh("Packing Material")},
				{"item_code": "PKG-CARTON-BOX", "qty": 1, "uom": "Nos", "source_warehouse": wh("Packing Material")},
			],
			"secondary_items": [],
		},
		{
			"item": "FG-GROUNDNUT-OIL-15L",
			"quantity": 1.0,
			"routing": "Oil Packing Route",
			"items": [
				{"item_code": "SF-FILTERED-GROUNDNUT-OIL", "qty": 13.725, "uom": "Kg", "source_warehouse": wh("Bulk Oil Tank 2")},
				{"item_code": "PKG-15L-TIN", "qty": 1, "uom": "Nos", "source_warehouse": wh("Packing Material")},
				{"item_code": "PKG-BRAND-LABEL", "qty": 1, "uom": "Nos", "source_warehouse": wh("Packing Material")},
			],
			"secondary_items": [],
		},
	]
	for spec in boms:
		if frappe.db.exists("BOM", {"item": spec["item"], "is_default": 1, "docstatus": 1}):
			continue
		route_steps = routes[spec["routing"]]
		bom = frappe.get_doc(
			{
				"doctype": "BOM",
				"item": spec["item"],
				"company": COMPANY,
				"quantity": spec["quantity"],
				"is_active": 1,
				"is_default": 1,
				"with_operations": 1,
				"transfer_material_against": "Work Order",
				"routing": spec["routing"],
				"operations": [
					{"operation": op, "workstation": ws, "sequence_id": i, "time_in_mins": mins, "batch_size": 1}
					for i, (op, ws, mins) in enumerate(route_steps, start=1)
				],
				"items": spec["items"],
				"secondary_items": spec["secondary_items"],
			}
		)
		bom.insert(ignore_permissions=True)
		bom.submit()

	frappe.db.commit()


def setup_parties():
	"""Create demo Supplier and Customers with Tamil Nadu GST details."""
	supplier = "Pollachi Agro Traders Pvt Ltd"
	s_gstin = gstin_with_check_digit("33AABCP4412M1Z")
	get_or_create(
		"Supplier",
		{"supplier_name": supplier},
		{
			"supplier_name": supplier,
			"supplier_group": "Raw Material" if frappe.db.exists("Supplier Group", "Raw Material") else "All Supplier Groups",
			"supplier_type": "Company",
			"country": COUNTRY,
			"gstin": s_gstin,
			"gst_category": "Registered Regular",
			"default_currency": CURRENCY,
		},
	)
	ensure_address("Supplier", supplier, "Pollachi", "642001", s_gstin)

	for cust, city, pin, prefix, pl in (
		("Kovai Supermarkets Pvt Ltd", "Coimbatore", "641001", "33AABCK7721N1Z", "Wholesale Price List"),
		("Salem Agro Feeds", "Salem", "636001", "33AABCS9910P1Z", "Dealer Price List"),
	):
		c_gstin = gstin_with_check_digit(prefix)
		get_or_create(
			"Customer",
			{"customer_name": cust},
			{
				"customer_name": cust,
				"customer_type": "Company",
				"customer_group": "Commercial" if frappe.db.exists("Customer Group", "Commercial") else "All Customer Groups",
				"territory": "India" if frappe.db.exists("Territory", "India") else "All Territories",
				"gstin": c_gstin,
				"gst_category": "Registered Regular",
				"default_currency": CURRENCY,
				"default_price_list": pl,
			},
		)
		ensure_address("Customer", cust, city, pin, c_gstin)
	frappe.db.commit()


def setup_all_masters():
	setup_company_and_warehouses()
	setup_items_and_qc()
	setup_workstations_and_boms()
	setup_parties()
