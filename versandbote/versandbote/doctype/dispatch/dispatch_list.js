frappe.listview_settings["Dispatch"] = {
	get_indicator(doc) {
		const colours = { Waiting: "orange", Queued: "blue", Sent: "green", Failed: "red" };
		return [__(doc.status), colours[doc.status] || "gray", `status,=,${doc.status}`];
	},
};
