frappe.query_reports["Oil Batch Expiry"] = {
	filters: [
		{fieldname: "item", label: __("Item"), fieldtype: "Link", options: "Item"},
		{fieldname: "within_days", label: __("Expiring Within (Days)"), fieldtype: "Int"},
		{fieldname: "include_zero_qty", label: __("Include Zero Qty"), fieldtype: "Check", default: 0},
	],
};
