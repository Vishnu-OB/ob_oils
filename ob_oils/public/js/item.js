frappe.ui.form.on("Item", {
	ob_pack_size_litres(frm) {
		frm.trigger("recalculate_net_oil_weight");
	},

	ob_oil_density_kg_per_l(frm) {
		frm.trigger("recalculate_net_oil_weight");
	},

	recalculate_net_oil_weight(frm) {
		const litres = flt(frm.doc.ob_pack_size_litres);
		const density = flt(frm.doc.ob_oil_density_kg_per_l);
		if (litres > 0 && density > 0) {
			frm.set_value("ob_net_oil_weight_kg", flt(litres * density, 4));
		} else {
			frm.set_value("ob_net_oil_weight_kg", 0);
		}
	},
});
