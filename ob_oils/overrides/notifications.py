import frappe
from frappe import _


def notify_supervisor_excess_loss(doc, loss_pct: float, limit_pct: float, settings):
	"""Create a deduplicated Notification Log alert for the configured production supervisor."""
	recipients = []
	if settings.get("supervisor_user"):
		recipients = [settings.supervisor_user]
	elif settings.get("supervisor_role"):
		users = frappe.get_all(
			"Has Role",
			filters={"role": settings.supervisor_role, "parenttype": "User"},
			pluck="parent",
		)
		recipients = [u for u in users if u != "Guest" and frappe.db.get_value("User", u, "enabled")]

	if not recipients:
		recipients = ["Administrator"]

	subject = _("Excess Oil Wastage ({0}% > {1}%) on {2} {3}").format(
		loss_pct, limit_pct, doc.doctype, doc.name
	)

	for user in set(recipients):
		if frappe.db.exists(
			"Notification Log",
			{
				"for_user": user,
				"document_type": doc.doctype,
				"document_name": doc.name,
				"subject": subject,
			},
		):
			continue
		frappe.get_doc(
			{
				"doctype": "Notification Log",
				"for_user": user,
				"from_user": frappe.session.user,
				"type": "Alert",
				"document_type": doc.doctype,
				"document_name": doc.name,
				"subject": subject,
				"email_content": _(
					"Work Order: {0}<br>Loss Reason: {1}<br>Recorded Loss: {2}% (Limit: {3}%)"
				).format(
					doc.get("work_order") or "-",
					doc.get("ob_loss_reason") or "-",
					loss_pct,
					limit_pct,
				),
			}
		).insert(ignore_permissions=True)
