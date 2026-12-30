// The form of a document with a rule: a button per rule that can still send it, the state of what the rules sent,
// and a note when the e-mail dialog sends the stored file. Only the public form API of the desk is used.
frappe.provide("versandbote");

// The translated label of a channel, which forms and lists show in place of its name.
versandbote.channel_label = (name) =>
	frappe.utils.escape_html((frappe.boot.versandbote_channel_labels || {})[name] || name || "");

versandbote.refresh = (frm) => {
	const doctypes = frappe.boot.versandbote_doctypes || [];
	if (!frm || frm.is_new() || frm.doc.docstatus === 2 || !doctypes.includes(frm.doctype)) {
		return;
	}
	const docname = frm.docname;
	frappe.xcall("versandbote.desk.rules_for", { doctype: frm.doctype, name: docname }).then((rules) => {
		if (frm.docname !== docname) {
			return;
		}
		const escape = frappe.utils.escape_html;
		const lines = [];
		rules.forEach((rule) => {
			if (!rule.dispatch) {
				frm.add_custom_button(escape(rule.title), () => versandbote.send(frm, rule), __("Send by Rule"));
				return;
			}
			lines.push(versandbote.dispatch_line(rule));
			if (rule.status === "Failed" && rule.may_send_again) {
				frm.add_custom_button(
					escape(rule.title),
					() => versandbote.retry(frm, rule.dispatch),
					__("Send Again")
				);
			}
		});
		if (rules.some((rule) => rule.use_in_email_dialog)) {
			lines.push(__("E-mails from this document carry its stored file instead of a new print."));
		}
		if (lines.length) {
			frm.set_intro(lines.join("<br>"), "blue");
		}
	});
};

// A person who reads the document but not the list of dispatches reaches its dispatch through this link.
versandbote.dispatch_line = (rule) => {
	const escape = frappe.utils.escape_html;
	const href = `/app/dispatch/${encodeURIComponent(rule.dispatch)}`;
	return __("{0}: {1}", [
		`<a href="${escape(href)}">${escape(rule.title)}</a>`,
		escape(__(rule.status)),
	]);
};

versandbote.send = (frm, rule) => {
	const escape = frappe.utils.escape_html;
	frappe.confirm(__("Send {0} by the rule {1}?", [escape(frm.docname), escape(rule.title)]), () => {
		frappe
			.xcall("versandbote.desk.send_by_rule", { doctype: frm.doctype, name: frm.docname, rule: rule.rule })
			.then((dispatch) => {
				frappe.show_alert({
					message: __("Dispatch {0}: {1}", [escape(dispatch.name), escape(__(dispatch.status))]),
				});
				frm.reload_doc();
			});
	});
};

versandbote.retry = (frm, dispatch) => {
	frappe.xcall("versandbote.desk.retry", { dispatch }).then(() => frm.reload_doc());
};

$(document).on("form-refresh", (event, frm) => versandbote.refresh(frm));
