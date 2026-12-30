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
- `versandbote/install.py`: what removing the app takes away beyond its module.
- `versandbote/translations/de.csv`: the German texts of the user interface.
- `versandbote/tests/`: the tests without a bench and the tests on a site.
