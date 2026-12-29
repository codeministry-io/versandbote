frappe.ui.form.on("Dispatch", {
	refresh(frm) {
		if (frm.doc.status !== "Failed") {
			return;
		}
		frm.add_custom_button(__("Send Again"), () => {
			frappe
				.xcall("versandbote.desk.retry", { dispatch: frm.doc.name })
				.then(() => frm.reload_doc());
		});
	},
});
