frappe.ui.form.on("Job Card", {
	refresh(frm) {
		frm.trigger("check_wastage_threshold");
	},

	ob_issued_material_qty(frm) {
		frm.trigger("recalculate_oil_metrics");
	},

	ob_oil_output_qty(frm) {
		frm.trigger("recalculate_oil_metrics");
	},

	ob_material_loss_qty(frm) {
		frm.trigger("recalculate_oil_metrics");
	},

	recalculate_oil_metrics(frm) {
		const issued = flt(frm.doc.ob_issued_material_qty);
		const oil_out = flt(frm.doc.ob_oil_output_qty);
		const loss = flt(frm.doc.ob_material_loss_qty) || flt(frm.doc.process_loss_qty);
		frm.set_value("ob_actual_yield_pct", issued > 0 && oil_out > 0 ? flt((oil_out / issued) * 100, 2) : 0);
		frm.set_value("ob_material_loss_pct", issued > 0 && loss > 0 ? flt((loss / issued) * 100, 2) : 0);
		frm.trigger("check_wastage_threshold");
	},

	check_wastage_threshold(frm) {
		const pct = flt(frm.doc.ob_material_loss_pct);
		if (pct <= 0) return;
		frappe.db.get_single_value("OB Oils Settings", "max_process_loss_percentage").then((limit) => {
			const max_pct = flt(limit);
			if (max_pct > 0 && pct > max_pct) {
				frm.dashboard.set_headline(
					__("Alert: Material Loss ({0}%) exceeds approved limit ({1}%).", [pct, max_pct]),
					"orange"
				);
			}
		});
	},
});
