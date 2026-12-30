// The form of a document with a rule: a button per rule that can still send it, the state of what the rules sent,
// and a note when the e-mail dialog sends the stored file; and the e-mail dialog of a document a rule with Send the
// Stored File from the E-Mail Dialog covers.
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

// Frappe offers no hook before its e-mail dialog opens. The form's menu, the print view and the timeline's New Email
// all create frappe.views.CommunicationComposer and may use what it returns at once, so that one constructor is
// wrapped: it builds Frappe's composer as before and, for a document a dialog rule covers, blocks sending until the
// server has answered and then applies the answer. Every other dialog, every reply or forward, and a dialog that
// Frappe reopens with recovered attachments after Undo Send is Frappe's own; without the constructor nothing is
// wrapped.
versandbote.governs = (opts) =>
	Boolean(
		opts.frm &&
			opts.frm.docname &&
			!opts.is_a_reply &&
			!opts.forward &&
			!opts.last_email &&
			!(opts.attachments && opts.attachments.length) &&
			(frappe.boot.versandbote_dialog_doctypes || []).includes(opts.frm.doctype)
	);

// The recipients Frappe fills in by itself for a form; any other value a caller set is kept.
versandbote.default_recipients = (opts) => {
	const doc = (opts.frm && opts.frm.doc) || {};
	return [doc.email, doc.email_id, doc.contact_email, ""].includes(opts.recipients || "");
};

// Whether the composer's own Send, its Schedule email entry and Ctrl+S may send: they all click the dialog's hidden
// primary button, which reaches send_action whether disabled or not, so send_action itself is guarded too.
versandbote.set_sending = (composer, allowed) => {
	composer.versandbote_state = allowed ? "ready" : composer.versandbote_state;
	if (allowed) {
		composer.dialog.enable_primary_action();
	} else {
		composer.dialog.disable_primary_action();
	}
	if (composer.$composer) {
		composer.$composer.find(".email-composer-send-btn, .email-composer-send-toggle").prop("disabled", !allowed);
	}
};

versandbote.apply_answer = (composer, opts, state) => {
	const dialog = composer.dialog;
	if (!state.governed) {
		versandbote.set_sending(composer, true);
		return;
	}
	if (state.state !== "ready") {
		composer.versandbote_state = "blocked";
		versandbote.close_composer(composer);
		frappe.msgprint({
			title: __("The E-Mail Is Not Opened"),
			message: frappe.utils.escape_html(state.message),
			indicator: "orange",
		});
		return;
	}
	dialog.set_value("attach_document_print", 0);
	composer.selected_attachments = composer.selected_attachments || new Set();
	composer.selected_attachments.add(state.file);
	composer.render_attachment_rows();
	if (state.recipients.length && versandbote.default_recipients(opts)) {
		dialog.set_value("recipients", state.recipients);
	}
	versandbote.set_sending(composer, true);
};

// Frappe's composer with its restore of the last unsent draft remembered, so that the server's answer is applied
// after it, and with send_action refusing until that answer is applied.
versandbote.guarded = (Original) =>
	class extends Original {
		set_values(...args) {
			const restored = super.set_values(...args);
			this.versandbote_restored = Promise.resolve(restored).catch(() => null);
			return restored;
		}

		send_action(...args) {
			if (this.versandbote_state !== "ready") {
				frappe.msgprint({
					title: __("The E-Mail Is Not Sent"),
					message: __(
						"Whether this document may be sent is still being checked, or the check failed; the e-mail is not sent."
					),
					indicator: "orange",
				});
				return undefined;
			}
			return super.send_action(...args);
		}
	};

// Closes a composer for good: Frappe's dialog is a Bootstrap modal, which ignores hide() while it is still being
// shown, so a composer still being shown closes once it is shown. Its unsent text is not kept for the next dialog.
versandbote.close_composer = (composer) => {
	const dialog = composer.dialog;
	const $wrapper = dialog.$wrapper;
	const modal = $wrapper && $wrapper.data ? $wrapper.data("bs.modal") : null;
	const close = () => {
		dialog.hide();
		if (composer.clear_cache) {
			composer.clear_cache();
		}
	};
	versandbote.forget_composer(composer);
	if (modal && modal._isTransitioning) {
		$wrapper.one("shown.bs.modal", close);
	} else {
		close();
	}
};

versandbote.forget_composer = (composer) => {
	if (versandbote.open_composers[composer.versandbote_key] === composer) {
		delete versandbote.open_composers[composer.versandbote_key];
	}
};

versandbote.open_composers = {};

versandbote.wrap_composer = () => {
	const Original = frappe.views && frappe.views.CommunicationComposer;
	if (!Original || Original.versandbote_wrapped) {
		return;
	}
	const Guarded = versandbote.guarded(Original);
	const Wrapped = function (opts) {
		if (!versandbote.governs(opts || {})) {
			return new Original(opts);
		}
		const key = `${opts.frm.doctype}\n${opts.frm.docname}`;
		const open = versandbote.open_composers[key];
		if (open && open.versandbote_state !== "blocked") {
			open.dialog.show();
			return open;
		}
		const composer = new Guarded(opts);
		composer.versandbote_key = key;
		versandbote.open_composers[key] = composer;
		if (composer.dialog.$wrapper && composer.dialog.$wrapper.one) {
			composer.dialog.$wrapper.one("hidden.bs.modal", () => versandbote.forget_composer(composer));
		}
		composer.versandbote_state = "pending";
		versandbote.set_sending(composer, false);
		const asked = frappe.xcall("versandbote.desk.dialog_state", {
			doctype: opts.frm.doctype,
			name: opts.frm.docname,
		});
		Promise.all([asked, composer.versandbote_restored])
			.then(([state]) => versandbote.apply_answer(composer, opts, state))
			.catch(() => {
				composer.versandbote_state = "blocked";
				composer.dialog.set_alert(
					__("Whether this document may be sent could not be checked; it is not sent. Try again later."),
					"danger"
				);
			});
		return composer;
	};
	Wrapped.prototype = Original.prototype;
	Wrapped.versandbote_wrapped = true;
	frappe.views.CommunicationComposer = Wrapped;
};

versandbote.wrap_composer();

$(document).on("form-refresh", (event, frm) => {
	versandbote.wrap_composer();
	versandbote.refresh(frm);
});
