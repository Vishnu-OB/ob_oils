frappe.query_reports["Oil Batch Traceability"] = {
	filters: [
		{fieldname: "item", label: __("Item"), fieldtype: "Link", options: "Item"},
		{fieldname: "batch_id", label: __("Batch / Source Batch"), fieldtype: "Link", options: "Batch"},
	],
};
