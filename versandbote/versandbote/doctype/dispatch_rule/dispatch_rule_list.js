frappe.listview_settings["Dispatch Rule"] = {
	onload(listview) {
		if (!frappe.model.can_create("Dispatch Rule")) {
			return;
		}
		listview.page.add_inner_button(__("Load Preset"), () => {
			const dialog = new frappe.ui.Dialog({
				title: __("Load Preset"),
				fields: [
					{
						fieldname: "preset",
						fieldtype: "Select",
						label: __("Preset"),
						options: [
							{ value: "invoice_email", label: __("Invoice by E-Mail on Submit") },
							{ value: "dunning_email", label: __("Dunning by E-Mail on Request") },
						],
						default: "invoice_email",
						reqd: 1,
					},
					{
						fieldname: "language",
						fieldtype: "Select",
						label: __("Language"),
						options: [
							{ value: "de", label: __("German") },
							{ value: "en", label: __("English") },
						],
						default: "de",
						reqd: 1,
					},
					{ fieldname: "company", fieldtype: "Link", options: "Company", label: __("Company"), reqd: 1 },
					{
						fieldname: "sender_account",
						fieldtype: "Link",
						options: "Email Account",
						label: __("Sender Account"),
						reqd: 1,
						get_query: () => ({ filters: { enable_outgoing: 1 } }),
					},
					{ fieldname: "bcc", fieldtype: "Small Text", label: __("BCC") },
				],
				primary_action_label: __("Load Preset"),
				primary_action(values) {
					frappe.xcall("versandbote.desk.load_preset", values).then((loaded) => {
						dialog.hide();
						const notes = loaded.notes.map((note) => `<li>${frappe.utils.escape_html(note)}</li>`);
						frappe.msgprint({
							title: __("The preset is loaded."),
							message: notes.length ? `<ul>${notes.join("")}</ul>` : __("The preset is loaded."),
						});
						frappe.set_route("Form", "Dispatch Rule", loaded.rule);
					});
				},
			});
			dialog.show();
		});
	},
};
