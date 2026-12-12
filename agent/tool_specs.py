"""OpenAI tool definitions (Responses API format), generated from the public methods of
restaurant.tools.Tools.

Names, parameters, types and required/optional come from the code itself (via
`inspect`), so they can't drift. Only the one-line descriptions live here.
"""
import inspect
import types
import typing

from restaurant.tools import Tools

# tool name -> (description, {parameter: description}). Order = order shown to the model.
DESCRIPTIONS: dict[str, tuple[str, dict[str, str]]] = {
    "set_service_type": (
        "Set delivery or pickup. Switching keeps the cart.",
        {"service_type": "'delivery' or 'pickup'"},
    ),
    "set_delivery_location": (
        "Set the delivery area by area name OR national address short code (give exactly one). "
        "Branch, fee and ETA follow from it.",
        {"area": "Area/neighbourhood name as the caller said it, e.g. 'النرجس'",
         "short_code": "National address short code, e.g. 'RNAB2931'",
         "landmark": "Landmark exactly as the caller said it (optional)",
         "building_note": "Building/apartment note for the driver (optional)"},
    ),
    "set_pickup_branch": (
        "Set the branch for a pickup order.",
        {"branch": "One of: ruh_olaya, ruh_narjis, ruh_malqa, jed_rawdah"},
    ),
    "set_customer_name": (
        "Save the caller's name (required before confirming a pickup order).",
        {"name": "The name as the caller said it"},
    ),
    "get_branch_info": (
        "Branch address, opening hours and whether it is open now. Read-only.",
        {"branch": "Branch id (e.g. ruh_olaya); leave empty for all branches"},
    ),
    "check_zone": (
        "Do we deliver to an area? Fee, ETA, branch and minimum order. Read-only: does NOT set "
        "the delivery location.",
        {"area": "Area name as the caller said it, e.g. 'الصحافة'"},
    ),
    "search_menu": (
        "Find dishes by name (Arabic or English). Returns item_id, base price and availability "
        "at the current branch. The FIRST match also includes its option groups, so if it is "
        "the dish the caller means, go straight to add_item.",
        {"query": "Only the dish words, e.g. 'شاورما دجاج'"},
    ),
    "get_item_details": (
        "Option groups of a dish: which are required, min/max, and price changes. "
        "Only needed for a match that is not the first one from search_menu.",
        {"item_id": "item_id from search_menu"},
    ),
    "add_item": (
        "Add a NEW line to the cart.",
        {"item_id": "item_id from search_menu",
         "quantity": "Whole number from 1 to 20",
         "options": 'Chosen options as {"group_id": ["option_id", ...]}; '
                    "every required group must be filled",
         "notes": "Free-text request, e.g. 'بدون بصل' (optional)"},
    ),
    "update_item": (
        "Change an existing cart line. Use this to change a quantity; never add a second line "
        "for the same dish. Only the values you pass change.",
        {"line_id": "line_id from the CURRENT STATE",
         "quantity": "New quantity, 1 to 20",
         "options": "Replaces the line's FULL option choice, same format as add_item",
         "notes": "New notes"},
    ),
    "remove_item": (
        "Remove a cart line.",
        {"line_id": "line_id from the CURRENT STATE"},
    ),
    "finish_ordering": (
        "The caller wants nothing more (e.g. 'لا بس كذا', 'خلاص'). Call it before the read-back. "
        "Adding a new dish later resets it.",
        {},
    ),
    "get_order_summary": (
        "Read-back: fresh totals and anything that blocks confirming. Read the order back to the "
        "caller from this result before asking them to confirm.",
        {},
    ),
    "confirm_order": (
        "Confirm the order. Only after get_order_summary and a clear yes from the caller.",
        {},
    ),
    "cancel_order": (
        "Cancel the order. Only if the caller clearly asks to cancel.",
        {},
    ),
    "log_complaint": (
        "Record a complaint and get a ticket ID. Keeps the cart. Logging again returns the same ticket.",
        {"details": "What happened, briefly, in the caller's words",
         "order_id": "Past order ID if the caller gave one (optional)",
         "branch": "Branch id if known (optional)"},
    ),
    "request_human": (
        "Transfer the call to a human colleague. Always allowed. Returns a summary for the human.",
        {"reason": "Why, briefly (e.g. 'caller asked', 'allergy question', 'angry about late order')"},
    ),
    "send_whatsapp": (
        "Send a WhatsApp message to the caller. The text is built from the order; each event is "
        "sent once. Say it was sent only if ok=true.",
        {"event": "'order_confirmed' (after confirm_order), 'location_pin' (delivery: link to "
                  "share the exact location), 'pickup_details' (confirmed pickup: branch address "
                  "and ready time), 'complaint_ticket' (after log_complaint)"},
    ),
}


def public_tool_names() -> list[str]:
    return [name for name, _ in inspect.getmembers(Tools, inspect.isfunction)
            if not name.startswith("_")]


def json_schema_for(annotation) -> dict:
    """Python type hint -> JSON schema. Only the types tools.py uses."""
    if typing.get_origin(annotation) in (typing.Union, types.UnionType):  # "X | None"
        annotation = next(a for a in typing.get_args(annotation) if a is not type(None))
    if annotation is str:
        return {"type": "string"}
    if annotation is int:
        return {"type": "integer"}
    if annotation == dict[str, list[str]]:
        return {"type": "object",
                "additionalProperties": {"type": "array", "items": {"type": "string"}}}
    raise TypeError(f"no JSON schema for {annotation!r}; add it to json_schema_for")


def build_tool_specs() -> list[dict]:
    missing = set(public_tool_names()) - set(DESCRIPTIONS)
    if missing:
        raise ValueError(f"tools without a description: {sorted(missing)}")

    specs = []
    for name, (description, param_descriptions) in DESCRIPTIONS.items():
        method = getattr(Tools, name)
        hints = typing.get_type_hints(method)
        properties, required = {}, []
        for param in list(inspect.signature(method).parameters.values())[1:]:  # skip self
            schema = json_schema_for(hints[param.name])
            if param.name in param_descriptions:
                schema["description"] = param_descriptions[param.name]
            properties[param.name] = schema
            if param.default is inspect.Parameter.empty:
                required.append(param.name)
        specs.append({
            "type": "function",
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required},
            # Strict mode would need every parameter required and fixed object keys;
            # options ({group_id: [...]}) has free keys, and tools validate everything anyway.
            "strict": False,
        })
    return specs
