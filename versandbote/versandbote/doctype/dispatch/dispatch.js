frappe.ui.form.on("Dispatch", {
	refresh(frm) {
		if (!frappe.user.has_role(["Versandbote Manager", "System Manager"])) {
			return;
		}
		if (frm.doc.status === "Failed") {
			frm.add_custom_button(__("Send Again"), () => {
				frappe
					.xcall("versandbote.desk.retry", { dispatch: frm.doc.name })
					.then(() => frm.reload_doc());
			});
		}
		if (["Sent", "Unknown", "Not Sent", "Failed"].includes(frm.doc.status)) {
			frm.add_custom_button(__("Send Again on Request"), () => {
				frappe.prompt(
					[{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason for Sending Again"), reqd: 1 }],
					(values) => {
						frappe
							.xcall("versandbote.desk.send_again", { dispatch: frm.doc.name, reason: values.reason })
							.then((again) => frappe.set_route("Form", "Dispatch", again.name));
					},
					__("Send Again on Request")
				);
			});
		}
	},
});
