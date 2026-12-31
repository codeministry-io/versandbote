app_name = "versandbote"
app_title = "Versandbote"
app_publisher = "encircle360 GmbH"
app_description = "Sends documents from ERPNext through a channel and keeps a record of every dispatch"
app_email = "oss@encircle360.com"
app_license = "AGPL-3.0-or-later"

required_apps = ["frappe/erpnext"]

# The icon of the module on the rail of ERPNext (dock/versandbote) and in the header of its sidebar.
app_include_icons = ["/assets/versandbote/icons/module-icons.svg"]

# The block Über Versandbote at the bottom of the workspace is a Custom HTML Block, which has no module; bench
# migrate imports it anew each time, and removing the app removes it (install.after_uninstall).
fixtures = [{"dt": "Custom HTML Block", "filters": [["name", "=", "Über Versandbote"]]}]

# The role Versandbote Manager exists after every install and migrate; removing the app takes away what it made.
after_install = ["versandbote.install.after_install"]
after_migrate = ["versandbote.install.after_migrate"]
before_uninstall = ["versandbote.install.before_uninstall"]
after_uninstall = ["versandbote.install.after_uninstall"]

# The button Send by Rule and the note about the stored file on the form of a document with a rule; it uses only the
# public form API of the desk (public/js/versandbote.js). The boot names the document types that have a rule.
app_include_js = ["/assets/versandbote/js/versandbote.js"]
extend_bootinfo = ["versandbote.desk.boot"]

# The receivables app Forderungsbote reads both for the actions of its dunning levels (docs/en/interfaces.md).
forderungsbote_dispatch_channels = ["email"]
forderungsbote_dispatch_rules = "versandbote.api.dunning_rules"

# The e-mail dialog sends the stored file of a document instead of a new print where a rule says so (dialog.py).
override_whitelisted_methods = {"frappe.core.doctype.communication.email.make": "versandbote.dialog.make"}

# A dispatch is open to whoever may read its document, and to nobody else (permissions.py).
has_permission = {"Dispatch": "versandbote.permissions.has_dispatch_permission"}
permission_query_conditions = {"Dispatch": "versandbote.permissions.dispatch_query"}

# The submit of any document records the dispatches of the rules of its type and schedules them for after the commit;
# a file attached to a field of a document may be the stored file a dispatch waits for (dispatching.py).
doc_events = {
	"*": {
		"after_insert": "versandbote.dispatching.on_insert",
		"on_submit": "versandbote.dispatching.on_submit",
		"on_cancel": "versandbote.dispatching.on_cancel",
	},
	"File": {
		"after_insert": "versandbote.dispatching.on_file_inserted",
		"on_update": "versandbote.dispatching.on_file_updated",
	},
}

# The sweep: the dispatches that wait for a stored file, and the status of what the channels queued.
scheduler_events = {"cron": {"*/5 * * * *": ["versandbote.dispatching.sweep"]}}

# The channels of this app; another app offers one the same way (docs/en/interfaces.md).
versandbote_channels = [
	"versandbote.channels.email.CHANNEL",
	"versandbote.channels.http.CHANNEL",
	"versandbote.channels.secret_email.CHANNEL",
]
