frappe.ui.form.on("Dispatch Target", {
	refresh(frm) {
		frappe.xcall("versandbote.desk.rule_choices", { document_type: "" }).then((choices) => {
			frm.set_df_property(
				"channel",
				"options",
				choices.channels.filter((channel) => channel.uses_target)
			);
		});
	},
});
