from flask import flash


def flash_form_errors(form):
    """Surface WTForms validation errors to the user (templates only show flashes)."""
    for field_name, errors in form.errors.items():
        field = getattr(form, field_name, None)
        label = field.label.text if field is not None and hasattr(field, "label") else field_name
        for err in errors:
            flash(f"{label}: {err}", "danger")
