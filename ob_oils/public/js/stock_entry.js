frappe.ui.form.on("Stock Entry", {
	refresh(frm) {
		frm.trigger("check_loss_alert");
	},

	fg_completed_qty(frm) {
		frm.trigger("recalculate_oil_metrics");
	},

	process_loss_qty(frm) {
		frm.trigger("recalculate_oil_metrics");
	},

	process_loss_percentage(frm) {
		frm.trigger("recalculate_oil_metrics");
	},

	recalculate_oil_metrics(frm) {
		if (frm.doc.purpose !== "Manufacture") return;
		let raw_in = 0;
		let fg_oil = 0;
		let cake = 0;
		(frm.doc.items || []).forEach((row) => {
			const qty = flt(row.transfer_qty || row.qty);
			const uom = row.stock_uom || row.uom;
			if (row.s_warehouse && !row.t_warehouse && uom === "Kg") {
				raw_in += qty;
			} else if (row.is_finished_item && uom === "Kg") {
				fg_oil += qty;
			} else if (row.t_warehouse && !row.is_finished_item && row.secondary_item_type === "By-Product") {
				cake += qty;
			}
		});
		frm.set_value("ob_oil_cake_qty", flt(cake, 3));
		frm.set_value("ob_oil_yield_pct", raw_in > 0 && fg_oil > 0 ? flt((fg_oil / raw_in) * 100, 2) : 0);
		if (raw_in > 0 && fg_oil > 0 && cake > 0) {
			const loss = Math.max(flt(frm.doc.process_loss_qty), Math.max(0, raw_in - fg_oil - cake));
			frm.set_value("ob_actual_loss_pct", flt((loss / raw_in) * 100, 2));
		}
		frm.trigger("check_loss_alert");
	},

	check_loss_alert(frm) {
		if (frm.doc.purpose !== "Manufacture") return;
		let pct = flt(frm.doc.ob_actual_loss_pct) || flt(frm.doc.process_loss_percentage);
		if (!pct && flt(frm.doc.fg_completed_qty) > 0 && flt(frm.doc.process_loss_qty) > 0) {
			pct = flt((flt(frm.doc.process_loss_qty) / flt(frm.doc.fg_completed_qty)) * 100, 2);
		}
		if (pct <= 0) return;

		frappe.db.get_single_value("OB Oils Settings", "max_process_loss_percentage").then((limit) => {
			const max_pct = flt(limit);
			if (max_pct > 0 && pct > max_pct) {
				frm.dashboard.set_headline(
					__("Alert: Process Loss ({0}%) exceeds approved limit ({1}%).", [pct, max_pct]),
					"orange"
				);
			}
		});
	},
});
