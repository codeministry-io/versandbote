# Architecture

[Deutsch](../de/architecture.md)

## Responsibility

Versandbote sends documents of ERPNext through a channel and keeps a record of every dispatch. The first channel is e-mail through ERPNext's own e-mail queue and e-mail accounts; later channels, such as a postal letter through a provider or a hand-over over HTTP, are meant to come as further channels of the same model. Versandbote renders nothing of its own: a document is sent as it is stored, or as ERPNext prints it.

## Place in the family

Versandbote requires only ERPNext. It imports no other app of the family; where it uses another app's data, it reads it by name when that app is installed, and every such interface is stated in its documentation. Other apps use Versandbote only through the interfaces it documents ([Interfaces](interfaces.md)).

## Parts

- `versandbote/hooks.py`: what the app registers with Frappe.
- `versandbote/versandbote/`: the module with its workspace and sidebar.
- `versandbote/dock/`: the entry on the rail of the desk.
- `versandbote/about.py` and `versandbote/about_block.py`: the block "About Versandbote" (the first without Frappe, covered to 100 %).
- `versandbote/core/`: what a rule and a dispatch mean, without Frappe and covered to 100 %: addresses, the hashes of what was sent and the rule key, the status, and the problems of a rule.
- `versandbote/channels/`: the contract of a channel (`contract.py`, without Frappe), the registry that reads the hook `versandbote_channels` (`registry.py`) and the built-in e-mail channel (`email.py`).
- `versandbote/dispatching.py`: the hook on the submit, the job that hands a dispatch to its channel, the hook on a new file and the sweep.
- `versandbote/api.py`: the functions other apps call ([Interfaces](interfaces.md)); `versandbote/desk.py`: the methods the desk calls.
- `versandbote/versandbote/doctype/`: Dispatch Rule and its child tables Dispatch Rule Template and Dispatch Rule Linked Attachment, Dispatch and its child tables Dispatch Recipient, Dispatch Attachment and Dispatch Attempt, and Dispatch Target.
- `versandbote/core/texts.py`: rendering subject and text in a sandbox that escapes every value (without Frappe).
- `versandbote/permissions.py`: who may read a dispatch.
- `versandbote/core/targets.py`: what a dispatch target may hold, the boundary of its base URL and the masking of secrets (without Frappe).
- `versandbote/presets.py` with `versandbote/core/presets.py` (texts and values, without Frappe): loading a preset; `versandbote/core/wording.py`, `core/einvoice.py` and `core/waiting.py`: the wording of payment, the embedded e-invoice of a PDF and how long a sending waits (without Frappe).
- `versandbote/dialog.py`: the wrap of the e-mail dialog's method; `versandbote/public/js/versandbote.js`: Send by Rule and the note on the form of a document.
- `versandbote/messages.py`: every message of the server (without Frappe).
- `versandbote/install.py`: the role Versandbote Manager, and what removing the app takes away beyond its module.
- `versandbote/translations/de.csv`: the German texts of the user interface.
- `versandbote/tests/`: the tests without a bench and the tests on a site.
