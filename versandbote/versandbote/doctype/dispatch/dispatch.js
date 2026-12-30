frappe.ui.form.on("Dispatch", {
	onload() {
		const channel = (frappe.meta.docfield_map.Dispatch || {}).channel;
		if (channel) {
			channel.formatter = (value) => versandbote.channel_label(value);
		}
	},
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
		if (frm.doc.status === "Failed" && frm.doc.stored_field) {
			frm.add_custom_button(__("Accept a New Stored File"), () => {
				frappe.prompt(
					[{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason for Accepting"), reqd: 1 }],
					(values) => {
						frappe
							.xcall("versandbote.desk.accept_stored_file", {
								dispatch: frm.doc.name,
								reason: values.reason,
							})
							.then(() => frm.reload_doc());
					},
					__("Accept a New Stored File")
				);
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
