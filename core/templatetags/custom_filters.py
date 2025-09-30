from django import template
register = template.Library()

@register.filter
def get_item(dictionary, key):
    return dictionary.get(key)

@register.filter
def percentage(value, total):
    """Calculate percentage and return as integer"""
    try:
        # Handle empty strings and None values
        if value is None or value == '' or value == 'None':
            return 0
        
        # Convert to float and handle potential string values
        score = float(value) if value is not None else 0
        total_marks = float(total) if total is not None else 1
        
        if total_marks > 0:
            percentage_value = (score / total_marks) * 100
            return int(percentage_value)
        return 0
    except (ValueError, TypeError, AttributeError) as e:
        print(f"Percentage calculation error: value={value}, total={total}, error={e}")
        return 0 