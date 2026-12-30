"""Whether a person reads every document of a type, without Frappe: the list of dispatches shows only the dispatches of
such types, because their condition cannot carry the restrictions of each document. A person reads a type without
restriction when a role gives read without the condition of being the owner, no user permission of the person applies
to the type, and no condition of another app narrows the list of the type."""

from collections.abc import Collection, Mapping


def owner_only(role_permissions: Mapping) -> bool:
	"""Whether reading needs being the owner of the document, as Frappe's role permissions say."""
	if not role_permissions.get("has_if_owner_enabled"):
		return False
	if_owner = role_permissions.get("if_owner") or {}
	return not any(role_permissions.get(kind) and kind not in if_owner for kind in ("select", "read"))


def user_permission_applies(doctype: str, linked: Collection[str], user_permissions: Mapping) -> bool:
	"""Whether a user permission restricts a type: one on the type itself, or on a type a link field of it points to,
	applicable to every type or to this one."""
	for allowed, entries in user_permissions.items():
		if allowed != doctype and allowed not in linked:
			continue
		if any(
			not entry.get("applicable_for") or entry.get("applicable_for") == doctype for entry in entries
		):
			return True
	return False


def unrestricted(
	doctype: str,
	role_permissions: Mapping,
	linked: Collection[str],
	user_permissions: Mapping,
	narrowed: bool,
) -> bool:
	if not (role_permissions.get("read") or role_permissions.get("select")):
		return False
	if owner_only(role_permissions):
		return False
	return not (user_permission_applies(doctype, linked, user_permissions) or narrowed)
