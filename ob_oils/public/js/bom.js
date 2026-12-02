frappe.ui.form.on("BOM", {
	refresh(frm) {
		frm.trigger("update_expected_yield");
	},

	quantity(frm) {
		frm.trigger("update_expected_yield");
		frm.trigger("sync_packed_oil_qty");
	},

	item(frm) {
		frm.trigger("sync_packed_oil_qty");
	},

	update_expected_yield(frm) {
		if (frm.doc.uom !== "Kg") return;
		const kg_in = (frm.doc.items || []).reduce((acc, row) => {
			const uom = row.stock_uom || row.uom;
			return uom === "Kg" ? acc + flt(row.stock_qty || row.qty) : acc;
		}, 0);
		const yield_pct = kg_in > 0 ? flt((flt(frm.doc.quantity) / kg_in) * 100, 2) : 0;
		if (flt(frm.doc.ob_expected_oil_yield_pct) !== yield_pct && frm.doc.docstatus === 0) {
			frm.set_value("ob_expected_oil_yield_pct", yield_pct);
		}
	},

	sync_packed_oil_qty(frm) {
		if (frm.doc.docstatus !== 0 || !frm.doc.item || !frm.doc.items?.length) return;
		frappe.db.get_value("Item", frm.doc.item, ["ob_processing_stage", "ob_net_oil_weight_kg"]).then((r) => {
			const d = r?.message;
			if (!d || d.ob_processing_stage !== "Packed Finished Oil" || flt(d.ob_net_oil_weight_kg) <= 0) return;
			const target_kg = flt(flt(d.ob_net_oil_weight_kg) * flt(frm.doc.quantity || 1), 4);
			(frm.doc.items || []).forEach((row) => {
				if (row.uom === "Kg" && flt(row.qty) === 0) {
					frappe.model.set_value(row.doctype, row.name, "qty", target_kg);
				}
			});
		});
	},
});
