import frappe
from frappe import _, bold
from frappe.utils import flt

from ob_oils.overrides.notifications import notify_supervisor_excess_loss
from ob_oils.overrides.utils import get_settings


def validate_job_card(doc, method=None):
	"""Sync batch reference, validate loss reasons, and compute actual yield % and loss % on Job Card."""
	if doc.get("ob_batch_no"):
		doc.batch_no = doc.ob_batch_no
	elif doc.get("batch_no") and not doc.get("ob_batch_no"):
		doc.ob_batch_no = doc.batch_no

	issued = flt(doc.get("ob_issued_material_qty"))
	oil_out = flt(doc.get("ob_oil_output_qty"))
	cake_out = flt(doc.get("ob_oil_cake_qty"))
	loss_qty = flt(doc.get("ob_material_loss_qty"))
	if issued < 0 or oil_out < 0 or cake_out < 0 or loss_qty < 0:
		frappe.throw(_("Issued, Oil Output, Oil Cake, and Material Loss quantities cannot be negative."))

	effective_loss = loss_qty or flt(doc.get("process_loss_qty"))
	if effective_loss > 0 and not doc.get("ob_loss_reason"):
		frappe.throw(_("Loss Reason is required when Material Loss or Process Loss is recorded."))

	if issued > 0 and effective_loss > issued:
		frappe.throw(
			_("Material Loss ({0} Kg) cannot exceed Raw Material Input ({1} Kg).").format(
				bold(effective_loss), bold(issued)
			)
		)

	doc.ob_actual_yield_pct = flt((oil_out / issued) * 100.0, 2) if issued > 0 and oil_out > 0 else 0.0
	doc.ob_material_loss_pct = flt((effective_loss / issued) * 100.0, 2) if issued > 0 and effective_loss > 0 else 0.0

	settings = get_settings()
	limit = flt(settings.max_process_loss_percentage)
	if limit > 0 and flt(doc.ob_material_loss_pct) > limit:
		frappe.msgprint(
			_("Material loss ({0}%) on {1} exceeds approved limit ({2}%). Supervisor will be notified.").format(
				bold(doc.ob_material_loss_pct), bold(doc.operation), bold(limit)
			),
			title=_("Excess Wastage Warning"),
			indicator="orange",
			alert=True,
		)


def on_submit_job_card(doc, method=None):
	settings = get_settings()
	if not settings.notify_supervisor_on_excess_loss:
		return
	limit = flt(settings.max_process_loss_percentage)
	if limit > 0 and flt(doc.ob_material_loss_pct) > limit:
		notify_supervisor_excess_loss(doc, loss_pct=flt(doc.ob_material_loss_pct), limit_pct=limit, settings=settings)
