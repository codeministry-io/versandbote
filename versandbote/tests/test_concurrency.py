"""Two workers at once on a real ERPNext site, each with a connection of its own: two sendings by the same rule at the
same moment, and two clicks on Send by Rule, get the same dispatch and no error, and two jobs that hand over the same dispatch at once send it once.

The workers need committed data, so this module makes a note and a rule of its own, commits them, and deletes
everything the workers wrote when a test ends."""

import threading
from unittest import mock

import frappe
from frappe.tests import IntegrationTestCase

from versandbote import api, dispatching
from versandbote.tests import helpers

setUpModule, tearDownModule = helpers.site_guard()

TITLE = "Versandbote concurrency note"


def in_two_workers(step) -> list:
	"""Runs a step in two threads that start together, each with a connection of its own, and returns what each
	returned or raised."""
	site, sites_path = frappe.local.site, frappe.local.sites_path
	barrier = threading.Barrier(2)
	results: list = [None, None]

	def work(index: int) -> None:
		frappe.init(site=site, sites_path=sites_path)
		frappe.connect()
		try:
			# A fresh transaction, as a request or a job starts with one.
			frappe.db.commit()  # nosemgrep: frappe-manual-commit -- nothing is written yet
			barrier.wait()
			results[index] = step()
			frappe.db.commit()  # nosemgrep: frappe-manual-commit -- a worker of its own, as a job is
		except Exception as error:
			frappe.db.rollback()
			results[index] = error
		finally:
			frappe.destroy()

	threads = [threading.Thread(target=work, args=(index,)) for index in range(2)]
	for thread in threads:
		thread.start()
	for thread in threads:
		thread.join()
	return results


class ConcurrencyTest(IntegrationTestCase):
	def setUp(self):
		patcher = mock.patch("frappe.enqueue")
		patcher.start()
		self.addCleanup(patcher.stop)
		self.note = frappe.get_doc({"doctype": "Note", "title": TITLE, "public": 1}).insert(
			ignore_permissions=True
		)
		self.rule = helpers.rule(
			title="Note by e-mail",
			document_type="Note",
			company=None,
			event="Manual",
			recipient_source="Fixed Addresses",
			recipients="one@example.com",
			bcc="",
			subject="Note {{ doc.title }}",
			message="<p>{{ doc.title }}</p>",
			attachment_source="None",
			attachment_field=None,
		)
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- the workers read in connections of their own
		self.addCleanup(self.remove_everything)

	def remove_everything(self) -> None:
		frappe.db.rollback()
		dispatches = frappe.get_all("Dispatch", filters={"document_name": self.note.name}, pluck="name")
		queues = frappe.get_all("Email Queue", filters={"reference_name": self.note.name}, pluck="name")
		communications = frappe.get_all(
			"Communication", filters={"reference_name": self.note.name}, pluck="name"
		)
		for child in ("Dispatch Recipient", "Dispatch Attachment", "Dispatch Attempt"):
			frappe.db.delete(child, {"parent": ("in", dispatches or [""])})
		frappe.db.delete("Dispatch", {"name": ("in", dispatches or [""])})
		frappe.db.delete("Email Queue Recipient", {"parent": ("in", queues or [""])})
		frappe.db.delete("Email Queue", {"name": ("in", queues or [""])})
		frappe.db.delete("Communication Link", {"parent": ("in", communications or [""])})
		frappe.db.delete("Communication", {"name": ("in", communications or [""])})
		for doctype, name in (
			("Note", self.note.name),
			("Dispatch Rule", self.rule.name),
			("Email Template", self.rule.email_template),
		):
			frappe.db.delete("Version", {"ref_doctype": doctype, "docname": name})
			frappe.db.delete("Comment", {"reference_doctype": doctype, "reference_name": name})
			frappe.db.delete(doctype, name)
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- removes what the workers committed

	def test_two_people_who_send_by_rule_at_once_get_the_same_dispatch(self):
		results = in_two_workers(lambda: api.send("Note", self.note.name, rule=self.rule.name).name)
		self.assertFalse([result for result in results if isinstance(result, Exception)], results)
		self.assertEqual(len(set(results)), 1)
		self.assertEqual(frappe.db.count("Dispatch", {"document_name": self.note.name}), 1)
		self.assertEqual(frappe.db.count("Email Queue", {"reference_name": self.note.name}), 1)

	def test_two_jobs_that_hand_over_one_dispatch_at_once_send_it_once(self):
		dispatch = dispatching.record_for_rule(self.rule, self.note)
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- the workers read in connections of their own
		results = in_two_workers(lambda: dispatching.process(dispatch.name))
		self.assertEqual(results, [None, None])
		recorded = frappe.get_doc("Dispatch", dispatch.name)
		self.assertEqual((recorded.status, len(recorded.attempts)), ("Queued", 1))
		self.assertEqual(frappe.db.count("Email Queue", {"reference_name": self.note.name}), 1)

	def test_two_clicks_on_send_by_rule_after_the_request_read_get_the_same_dispatch(self):
		"""A request has read the database before it sends, as a request of the desk does; the second click starts its
		transaction anew and finds the first click's dispatch."""
		from versandbote import desk

		def click() -> str:
			frappe.db.get_value("Dispatch Rule", self.rule.name, "title")
			return desk.send_by_rule("Note", self.note.name, self.rule.name)["name"]

		results = in_two_workers(click)
		self.assertFalse([result for result in results if isinstance(result, Exception)], results)
		self.assertEqual(len(set(results)), 1)
		self.assertEqual(frappe.db.count("Email Queue", {"reference_name": self.note.name}), 1)
