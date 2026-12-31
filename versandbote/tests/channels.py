"""A channel for the tests only, which an app would offer through its hook versandbote_channels: it sends to a
Dispatch Target and keeps what it was handed, instead of reaching a service. The tests put it beside the e-mail
channel by patching the hook."""

HOOK_ENTRY = "versandbote.tests.channels.CHANNEL"


class UploadChannel:
	name = "example_upload"
	label = "Example Upload"
	uses_target = True

	def __init__(self):
		self.handed: list[dict] = []
		self.endpoints: list[dict] = []

	def send(self, message: dict) -> dict:
		import frappe

		self.handed.append(message)
		self.endpoints.append(frappe.get_attr("versandbote.api.target_endpoint")(message["target"]))
		return {"status": "Sent", "reference_type": None, "reference_name": None}

	def status(self, reference_type, reference_name):
		return None

	def contact(self, document) -> list[str]:
		return [document.name]


CHANNEL = UploadChannel()


ONCE_HOOK_ENTRY = "versandbote.tests.channels.ONCE_CHANNEL"


class OnceChannel:
	"""A channel without recipients whose hand-over cannot be taken back; it keeps what the dispatch said at the
	moment it was handed the message."""

	name = "example_once"
	label = "Example Once"
	uses_target = True
	uses_recipients = False
	hands_over_once = True

	def __init__(self):
		self.handed: list[dict] = []
		self.status_while_sending: list[str] = []
		self.answer: dict = {"status": "Sent"}

	def send(self, message: dict) -> dict:
		import frappe

		self.handed.append(message)
		self.status_while_sending.append(frappe.db.get_value("Dispatch", message["dispatch"], "status"))
		if isinstance(self.answer, BaseException):
			raise self.answer
		return self.answer

	def status(self, reference_type, reference_name):
		return None

	def contact(self, document) -> list[str]:
		return []


ONCE_CHANNEL = OnceChannel()
