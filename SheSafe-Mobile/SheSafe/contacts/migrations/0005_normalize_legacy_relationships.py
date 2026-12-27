from django.db import migrations


LEGACY_RELATIONSHIP_MAP = {
    "mother": "parent",
    "mom": "parent",
    "father": "parent",
    "dad": "parent",
    "parent": "parent",
    "sister": "sibling",
    "brother": "sibling",
    "sibling": "sibling",
    "friend": "friend",
    "relative": "relative",
    "aunt": "relative",
    "uncle": "relative",
    "cousin": "relative",
    "guardian": "guardian",
    "spouse": "guardian",
    "partner": "guardian",
    "husband": "guardian",
    "wife": "guardian",
    "other": "other",
}

VALID_RELATIONSHIPS = {"parent", "sibling", "friend", "relative", "guardian", "other"}


def normalize_relationships(apps, schema_editor):
    TrustedContact = apps.get_model("contacts", "TrustedContact")
    for contact in TrustedContact.objects.all():
        raw = (contact.relationship or "").strip().lower()
        mapped = LEGACY_RELATIONSHIP_MAP.get(raw)
        if mapped is None:
            mapped = raw if raw in VALID_RELATIONSHIPS else "other"
        if contact.relationship != mapped:
            contact.relationship = mapped
            contact.save(update_fields=["relationship"])


class Migration(migrations.Migration):

    dependencies = [
        ("contacts", "0004_alter_sosalert_options_alter_trustedcontact_options_and_more"),
    ]

    operations = [
        migrations.RunPython(normalize_relationships, migrations.RunPython.noop),
    ]
