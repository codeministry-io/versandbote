"""One mail over SMTP to one address, without Frappe: the connection is encrypted and checked, and what each ending says
about whether the mail went out. A small server of the test answers on the local machine."""

import smtplib
import ssl
import threading
from email import message_from_bytes, policy
from socketserver import StreamRequestHandler, TCPServer
from unittest import TestCase, mock

from versandbote import messages
from versandbote.core import smtp
from versandbote.core.http import NotHandedOver

SENDER = "billing@example.com"
ADDRESS = "inbox-4711@example.com"


class Server(StreamRequestHandler):
	"""Speaks as much SMTP as one mail needs; `replies` changes the reply to a command, and None hangs up instead."""

	def handle(self):
		server = self.server
		self.wfile.write(b"220 ready\r\n")
		while line := self.rfile.readline().decode().strip():
			command = line.split(" ")[0].split(":")[0].upper()
			server.commands.append(line)
			reply = server.replies.get(
				command,
				{"DATA": "354 go on", "EHLO": "250 example", "QUIT": "221 bye"}.get(command, "250 ok"),
			)
			if reply is None:
				return
			self.wfile.write(f"{reply}\r\n".encode())
			if command == "DATA" and reply.startswith("354"):
				content = b""
				while not content.endswith(b"\r\n.\r\n"):
					content += self.rfile.readline()
				server.mails.append(content)
				if server.replies.get("END", "") is None:
					return
				self.wfile.write(f"{server.replies.get('END', '250 kept')}\r\n".encode())


class DeliverTest(TestCase):
	def setUp(self):
		self.server = TCPServer(("127.0.0.1", 0), Server)
		self.server.commands, self.server.mails, self.server.replies = [], [], {}
		thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01})
		thread.start()

		def stop():
			self.server.shutdown()
			thread.join()
			self.server.server_close()

		self.addCleanup(stop)

	def deliver(self, **replies):
		self.server.replies = replies
		self.server.commands.clear()
		self.server.mails.clear()
		session = smtplib.SMTP(*self.server.server_address, local_hostname="example.com", timeout=5)
		try:
			return smtp.deliver(session, SENDER, ADDRESS, b"Subject: x\r\n\r\ntext\r\n")
		finally:
			smtp.close(session)

	def test_a_mail_the_server_took_is_sent(self):
		answer = self.deliver()
		self.assertEqual((answer.status, answer.code, answer.reply), ("Sent", None, 250))
		self.assertEqual(self.server.mails, [b"Subject: x\r\n\r\ntext\r\n.\r\n"])
		self.assertIn(f"rcpt to:<{ADDRESS}>", self.server.commands)

	def test_a_refusal_at_any_point_sent_nothing(self):
		for replies, reply in (
			({"MAIL": "550 no"}, 550),
			({"RCPT": f"550 5.1.1 {ADDRESS} unknown"}, 550),
			({"DATA": "451 later"}, 451),
			({"END": "552 too large"}, 552),
		):
			with self.subTest(replies=replies):
				answer = self.deliver(**replies)
				self.assertEqual(
					(answer.status, answer.code, answer.reply), ("Failed", "mail_refused", reply)
				)

	def test_a_connection_that_ends_before_the_text_sent_nothing_and_after_it_nobody_knows(self):
		answer = self.deliver(RCPT=None)
		self.assertEqual((answer.status, answer.code, answer.reply), ("Failed", "mail_broke_off", None))
		answer = self.deliver(END=None)
		self.assertEqual((answer.status, answer.code, answer.reply), ("Unknown", "mail_no_answer", None))
		self.assertEqual(len(self.server.mails), 1)


class ConnectTest(TestCase):
	def test_the_certificate_is_checked_on_both_ways_to_an_encrypted_connection(self):
		for name, settings in (("SMTP_SSL", {"use_ssl": 1, "port": 0}), ("SMTP", {"use_tls": 1, "port": 0})):
			with self.subTest(way=name), mock.patch.object(smtp.smtplib, name) as made:
				login = mock.Mock()
				session = smtp.connect({"server": "smtp.example.com", **settings}, login)
				self.assertIs(session, made.return_value)
				context = (made if name == "SMTP_SSL" else session.starttls).call_args.kwargs["context"]
				self.assertEqual((context.verify_mode, context.check_hostname), (ssl.CERT_REQUIRED, True))
				self.assertEqual(
					made.call_args.args, ("smtp.example.com", 465 if name == "SMTP_SSL" else 587)
				)
				login.assert_called_once_with(session)

	def test_an_account_without_encryption_is_refused(self):
		with self.assertRaises(NotHandedOver) as raised:
			smtp.connect({"server": "smtp.example.com", "port": 25}, mock.Mock())
		self.assertEqual(raised.exception.code, "mail_not_encrypted")

	def test_no_connection_and_no_login_hand_nothing_over_and_close_what_was_opened(self):
		settings = {"server": "smtp.example.com", "port": 587, "use_tls": 1}
		with (
			mock.patch.object(smtp.smtplib, "SMTP", side_effect=OSError("refused")),
			self.assertRaises(NotHandedOver) as raised,
		):
			smtp.connect(settings, mock.Mock())
		self.assertEqual(raised.exception.code, "mail_no_connection")
		for error, code in (
			(smtplib.SMTPAuthenticationError(535, b"no"), "mail_login_refused"),
			(OSError("gone"), "mail_no_connection"),
		):
			with self.subTest(code=code), mock.patch.object(smtp.smtplib, "SMTP") as made:
				with self.assertRaises(NotHandedOver) as raised:
					smtp.connect(settings, mock.Mock(side_effect=error))
				self.assertEqual(raised.exception.code, code)
				made.return_value.close.assert_called_once_with()


class ComposeTest(TestCase):
	def test_a_mail_with_both_texts_and_its_files(self):
		content = smtp.compose(
			sender=("Muster Buchhaltung", SENDER),
			recipient=ADDRESS,
			subject="Beleg für März",
			text="Grüße",
			html="<p>Grüße</p>",
			files=[("Beleg 1.pdf", b"%PDF-1.7 x"), ("daten.bin", b"abc")],
			message_id="<key@example.com>",
			date="Mon, 02 Mar 2026 10:00:00 +0100",
		)
		content.decode("ascii")
		self.assertNotIn(b"\n", content.replace(b"\r\n", b""))
		mail = message_from_bytes(content, policy=policy.default)
		self.assertEqual(
			(mail["From"], mail["To"], mail["Subject"], mail["Message-ID"], mail["Date"]),
			(
				f"Muster Buchhaltung <{SENDER}>",
				ADDRESS,
				"Beleg für März",
				"<key@example.com>",
				"Mon, 02 Mar 2026 10:00:00 +0100",
			),
		)
		self.assertEqual(mail.get_body(("plain",)).get_content().strip(), "Grüße")
		self.assertEqual(mail.get_body(("html",)).get_content().strip(), "<p>Grüße</p>")
		self.assertEqual(
			[
				(part.get_filename(), part.get_content_type(), part.get_content())
				for part in mail.iter_attachments()
			],
			[
				("Beleg 1.pdf", "application/pdf", b"%PDF-1.7 x"),
				("daten.bin", "application/octet-stream", b"abc"),
			],
		)


class MessagesTest(TestCase):
	def test_every_code_has_a_message(self):
		self.assertEqual(sorted(messages.MAIL_PROBLEMS), sorted(smtp.CODES))
