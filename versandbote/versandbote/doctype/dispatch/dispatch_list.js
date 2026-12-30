frappe.listview_settings["Dispatch"] = {
	formatters: {
		channel: (value) => versandbote.channel_label(value),
	},
	get_indicator(doc) {
		const colours = {
			Waiting: "orange",
			Queued: "blue",
			Sent: "green",
			Failed: "red",
			Unknown: "gray",
			"Not Sent": "darkgrey",
		};
		return [__(doc.status), colours[doc.status] || "gray", `status,=,${doc.status}`];
	},
};
