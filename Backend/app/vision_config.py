"""Editable zero-shot SKU catalog and constrained Ollama response schema."""

CATALOG = {
    "capacitor": {"category": "electrical", "cmd": "A", "hint": "small cylindrical electronic component with two metal leads"},
    "bo_motor": {"category": "electrical", "cmd": "A", "hint": "bright yellow rectangular DC gear motor with white shaft"},
    "breadboard": {"category": "electrical", "cmd": "A", "hint": "white rectangular plastic solderless board with grid of tiny holes"},
    "wrench": {"category": "mechanical", "cmd": "B", "hint": "flat silver metal spanner or wrench"},
    "screwdriver": {"category": "mechanical", "cmd": "B", "hint": "metal shaft with translucent green plastic handle"},
    "wire_stripper": {"category": "mechanical", "cmd": "B", "hint": "pliers or stripper tool with blue rubber handles"},
}

SKU_OPTIONS = [*CATALOG, "unknown", "empty_belt"]

RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "sku": {"type": "string", "enum": SKU_OPTIONS},
        "condition": {"type": "string", "enum": ["good", "damaged", "na"]},
    },
    "required": ["sku", "condition"],
}

_catalog_lines = "\n".join(f"- {sku}: {item['hint']}" for sku, item in CATALOG.items())
PROMPT = f"""Inspect the center of this conveyor camera image.
If no electrical or mechanical component is centered in the frame (empty belt or table, shadows, or stray clutter only), return sku="empty_belt" and condition="na".
Otherwise choose exactly one sku from this catalog:
{_catalog_lines}
If an object is present but does not match any catalog item, return sku="unknown" and condition="na".
Set condition to "good", "damaged" (visibly broken, bent, cracked, or missing parts), or "na" (for unknown or empty_belt).
Return only JSON matching the supplied schema."""
