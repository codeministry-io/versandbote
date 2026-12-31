frappe.ui.form.on("Dispatch Rule", {
	setup(frm) {
		frm.set_query("document_type", () => ({ filters: { istable: 0, issingle: 0 } }));
		frm.set_query("sender_account", () => ({ filters: { enable_outgoing: 1 } }));
		frm.set_query("print_format", () => ({ filters: { doc_type: frm.doc.document_type } }));
		frm.set_query("target", () => ({ filters: { channel: frm.doc.channel, disabled: 0 } }));
	},
	refresh(frm) {
		frm.trigger("load_choices");
		if (!frm.is_new() && frappe.user.has_role(["Versandbote Manager", "System Manager"])) {
			frm.add_custom_button(__("Mark a Document as Sent Elsewhere"), () => frm.trigger("mark_as_sent"));
		}
	},
	mark_as_sent(frm) {
		frappe.prompt(
			[
				{
					fieldname: "name",
					fieldtype: "Link",
					options: frm.doc.document_type,
					label: __("Document"),
					reqd: 1,
				},
				{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 },
			],
			(values) => {
				frappe
					.xcall("versandbote.desk.mark_as_sent", {
						rule: frm.doc.name,
						name: values.name,
						reason: values.reason,
					})
					.then((names) => frappe.set_route("Form", "Dispatch", names[0]));
			},
			__("Mark a Document as Sent Elsewhere")
		);
	},
	channel(frm) {
		frm.trigger("show_recipients");
	},
	// A channel that sends to its target only has no recipients.
	show_recipients(frm) {
		const channel = (frm.versandbote_channels || []).find((row) => row.value === frm.doc.channel);
		frm.toggle_display(
			["recipient_source", "recipient_field", "recipients", "cc", "bcc"],
			!channel || channel.uses_recipients
		);
	},
	document_type(frm) {
		frm.trigger("load_choices");
	},
	load_choices(frm) {
		frappe
			.xcall("versandbote.desk.rule_choices", { document_type: frm.doc.document_type || "" })
			.then((choices) => {
				frm.set_df_property("channel", "options", choices.channels);
				frm.versandbote_channels = choices.channels;
				frm.trigger("show_recipients");
				frm.set_df_property("recipient_field", "options", [""].concat(choices.recipient_fields));
				frm.set_df_property("date_field", "options", [""].concat(choices.date_fields));
				frm.set_df_property("attachment_field", "options", [""].concat(choices.attachment_fields));
			});
	},
});
