"""Seed the three required product categories."""

from django.db import migrations


CATEGORIES = [
    {
        "slug": "motorcycle-parts",
        "name": "Motorcycle Parts",
        "icon": "wrench",
        "description": "Brake pads, filters, chains and other motorcycle parts.",
    },
    {
        "slug": "accessories",
        "name": "Accessories",
        "icon": "tag",
        "description": "Helmets, gloves and riding gear.",
    },
    {
        "slug": "engine-oils",
        "name": "Engine Oils",
        "icon": "droplet",
        "description": "Lubricants and fluids.",
    },
]


def seed_categories(apps, schema_editor):
    Category = apps.get_model("inventory", "Category")
    for entry in CATEGORIES:
        Category.objects.get_or_create(
            slug=entry["slug"],
            defaults={
                "name": entry["name"],
                "icon": entry["icon"],
                "description": entry["description"],
                "is_active": True,
            },
        )


def unseed_categories(apps, schema_editor):
    Category = apps.get_model("inventory", "Category")
    Category.objects.filter(
        slug__in=[entry["slug"] for entry in CATEGORIES],
        products__isnull=True,
    ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("inventory", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_categories, unseed_categories),
    ]
