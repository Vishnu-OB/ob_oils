frappe.query_reports["Stage-wise Manufacturing Loss"] = {
	filters: [
		{fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company"},
		{fieldname: "work_order", label: __("Work Order"), fieldtype: "Link", options: "Work Order"},
		{fieldname: "from_date", label: __("From Date"), fieldtype: "Date"},
		{fieldname: "to_date", label: __("To Date"), fieldtype: "Date"},
	],
};
