frappe.query_reports["Tank-wise Oil Stock"] = {
	filters: [
		{fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company"},
		{fieldname: "warehouse", label: __("Tank Warehouse"), fieldtype: "Link", options: "Warehouse"},
	],
};
